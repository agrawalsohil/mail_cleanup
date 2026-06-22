"""Thin wrapper over the Gmail API.

Keeps all raw API calls, pagination, batching and `dry_run` handling in one place so
the rule/triage engines stay pure and testable. Write methods log instead of acting
when ``dry_run=True``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Gmail batchModify / batchDelete accept at most 1000 ids per request.
_BATCH_LIMIT = 1000


@dataclass
class MessageMeta:
    """Lightweight view of a message used by the engines."""

    id: str
    thread_id: str
    sender: str          # raw From header, e.g. 'Acme <news@acme.com>'
    subject: str
    label_ids: list[str]
    has_list_unsubscribe: bool


def _chunked(items: list[str], size: int = _BATCH_LIMIT):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def _header(headers: list[dict], name: str) -> str:
    name = name.lower()
    for h in headers:
        if h.get("name", "").lower() == name:
            return h.get("value", "")
    return ""


class GmailClient:
    """Authorized Gmail operations scoped to the user's own mailbox ('me')."""

    def __init__(self, service, dry_run: bool = True):
        self.service = service
        self.dry_run = dry_run
        self._messages = service.users().messages()
        self._labels = service.users().labels()

    # -- read ---------------------------------------------------------------

    def get_profile(self) -> dict:
        return self.service.users().getProfile(userId="me").execute()

    def search_ids(self, query: str, max_results: int = 0) -> list[str]:
        """Return message ids matching a Gmail search *query*.

        max_results=0 means no cap (paginate fully).
        """
        ids: list[str] = []
        page_token = None
        while True:
            req = self._messages.list(
                userId="me",
                q=query,
                pageToken=page_token,
                maxResults=500,
                fields="messages/id,nextPageToken",
            )
            resp = req.execute()
            for m in resp.get("messages", []):
                ids.append(m["id"])
                if max_results and len(ids) >= max_results:
                    return ids
            page_token = resp.get("nextPageToken")
            if not page_token:
                return ids

    def _meta_get_request(self, message_id: str):
        return self._messages.get(
            userId="me",
            id=message_id,
            format="metadata",
            metadataHeaders=["From", "Subject", "List-Unsubscribe"],
            fields="id,threadId,labelIds,payload/headers",
        )

    @staticmethod
    def _meta_from_msg(msg: dict) -> MessageMeta:
        headers = msg.get("payload", {}).get("headers", [])
        return MessageMeta(
            id=msg["id"],
            thread_id=msg.get("threadId", ""),
            sender=_header(headers, "From"),
            subject=_header(headers, "Subject"),
            label_ids=msg.get("labelIds", []),
            has_list_unsubscribe=bool(_header(headers, "List-Unsubscribe")),
        )

    def get_meta(self, message_id: str) -> MessageMeta:
        """Fetch the headers + labels we need for one message."""
        return self._meta_from_msg(self._meta_get_request(message_id).execute())

    def sample_batch(self, ids: list[str], chunk: int = 50, progress=None) -> dict[str, tuple[bool, int]]:
        """Fetch (is_bulk, size_bytes) for many message ids via batch HTTP.

        "Bulk" is detected from any of several headers list/marketing senders set —
        ``List-Unsubscribe``, ``List-Unsubscribe-Post``, ``List-Id``, or
        ``Precedence: bulk|list|junk`` — not just ``List-Unsubscribe`` (some senders put
        the unsubscribe link only in the body and set ``List-Id``/``Precedence`` instead).
        Retries 429/403-rate-limit/5xx; 404s are skipped. Returns {id: (is_bulk, size)}.
        """
        import time

        out: dict[str, tuple[bool, int]] = {}
        pending = list(dict.fromkeys(ids))   # dedupe: batch request_ids must be unique

        for _ in (1, 2, 3):
            failed: list[str] = []

            def _cb(request_id, response, exception, _failed=failed):
                if exception is None:
                    headers = response.get("payload", {}).get("headers", [])
                    precedence = _header(headers, "Precedence").strip().lower()
                    is_bulk = bool(
                        _header(headers, "List-Unsubscribe")
                        or _header(headers, "List-Unsubscribe-Post")
                        or _header(headers, "List-Id")
                        or precedence in ("bulk", "list", "junk")
                    )
                    out[request_id] = (is_bulk, int(response.get("sizeEstimate", 0)))
                    return
                status = getattr(getattr(exception, "resp", None), "status", None)
                if status == 404:
                    return
                rate_limited = status == 429 or (
                    status == 403 and "ratelimit" in str(exception).lower()
                )
                if rate_limited or status in (500, 503):
                    _failed.append(request_id)
                else:
                    raise exception

            for group in _chunked(pending, chunk):
                batch = self.service.new_batch_http_request(callback=_cb)
                for mid in group:
                    batch.add(
                        self._messages.get(
                            userId="me", id=mid, format="metadata",
                            metadataHeaders=["List-Unsubscribe", "List-Unsubscribe-Post",
                                             "List-Id", "Precedence"],
                            fields="sizeEstimate,payload/headers",
                        ),
                        request_id=mid,
                    )
                batch.execute()
                if progress:
                    progress(len(out))
                time.sleep(1.1)  # ~45 gets/sec, under the 250 quota-units/sec ceiling

            pending = failed
            if not pending:
                break
            logger.warning("Retrying %d rate-limited samples", len(pending))
            time.sleep(2)
        return out

    def fetch_senders(self, ids: list[str], chunk: int = 40, progress=None) -> dict[str, str]:
        """Batch-fetch the raw ``From`` header for many message ids.

        Returns {id: from_header}. Used by the full-inbox sender scan. messages.get costs
        ~5 quota units each and Gmail's per-user ceiling is ~250 units/sec, so we send
        small batches (~40) with a pause to stay around ~200 units/sec, and back off on
        rate-limit responses. Gmail signals rate limits as **403 rateLimitExceeded** (not
        only 429), so both are treated as retryable. 404s are skipped.
        """
        import time

        out: dict[str, str] = {}
        pending = list(dict.fromkeys(ids))

        for attempt in range(6):
            failed: list[str] = []

            def _cb(request_id, response, exception, _failed=failed):
                if exception is None:
                    headers = response.get("payload", {}).get("headers", [])
                    out[request_id] = _header(headers, "From")
                    return
                status = getattr(getattr(exception, "resp", None), "status", None)
                if status == 404:
                    return
                rate_limited = status == 429 or (
                    status == 403 and "ratelimit" in str(exception).lower()
                )
                if rate_limited or status in (500, 503):
                    _failed.append(request_id)
                else:
                    raise exception

            for group in _chunked(pending, chunk):
                batch = self.service.new_batch_http_request(callback=_cb)
                for mid in group:
                    batch.add(
                        self._messages.get(
                            userId="me", id=mid, format="metadata",
                            metadataHeaders=["From"], fields="payload/headers",
                        ),
                        request_id=mid,
                    )
                batch.execute()
                if progress:
                    progress(len(out))
                time.sleep(1.0)  # ~40 gets/sec -> ~200 quota units/sec, under the ceiling

            pending = failed
            if not pending:
                break
            backoff = min(2 ** attempt, 30)
            logger.warning("Retrying %d rate-limited sender fetches in %ds", len(pending), backoff)
            time.sleep(backoff)
        return out

    def is_in_trash(self, message_id: str) -> bool:
        """Return True if the message still carries the TRASH label.

        Returns False if the message no longer exists (404) — already gone.
        """
        from googleapiclient.errors import HttpError

        try:
            msg = self._messages.get(
                userId="me", id=message_id, format="minimal", fields="labelIds"
            ).execute()
        except HttpError as e:
            if e.resp.status == 404:
                return False
            raise
        return "TRASH" in msg.get("labelIds", [])

    # -- labels -------------------------------------------------------------

    def ensure_label(self, name: str) -> str:
        """Return the id of label *name*, creating it if missing.

        In dry_run, a missing label is not created; returns a placeholder id so the
        caller can still report intended actions.
        """
        existing = self._labels.list(userId="me", fields="labels(id,name)").execute()
        for lbl in existing.get("labels", []):
            if lbl["name"] == name:
                return lbl["id"]
        if self.dry_run:
            logger.info("[dry-run] would create label %r", name)
            return f"DRYRUN_LABEL:{name}"
        created = self._labels.create(
            userId="me",
            body={
                "name": name,
                "labelListVisibility": "labelShow",
                "messageListVisibility": "show",
            },
        ).execute()
        logger.info("Created label %r (%s)", name, created["id"])
        return created["id"]

    # -- write --------------------------------------------------------------

    def batch_modify(
        self, ids: list[str], add: list[str] | None = None, remove: list[str] | None = None
    ) -> int:
        """Add/remove labels on many messages. Returns count affected."""
        if not ids:
            return 0
        if self.dry_run:
            logger.info(
                "[dry-run] would modify %d messages (add=%s remove=%s)",
                len(ids), add, remove,
            )
            return len(ids)
        body = {"ids": [], "addLabelIds": add or [], "removeLabelIds": remove or []}
        for chunk in _chunked(ids):
            body["ids"] = chunk
            self._messages.batchModify(userId="me", body=body).execute()
        logger.info("Modified %d messages (add=%s remove=%s)", len(ids), add, remove)
        return len(ids)

    def trash(self, ids: list[str]) -> int:
        """Move messages to Trash (recoverable)."""
        return self.batch_modify(ids, add=["TRASH"], remove=["INBOX"])

    def batch_delete(self, ids: list[str]) -> int:
        """PERMANENTLY delete messages. Irreversible. Returns count deleted."""
        if not ids:
            return 0
        if self.dry_run:
            logger.info("[dry-run] would PERMANENTLY delete %d messages", len(ids))
            return len(ids)
        for chunk in _chunked(ids):
            self._messages.batchDelete(userId="me", body={"ids": chunk}).execute()
        logger.info("Permanently deleted %d messages", len(ids))
        return len(ids)
