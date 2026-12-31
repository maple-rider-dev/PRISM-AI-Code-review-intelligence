"""Code for measuring a model. Each case is a new file in a pull request.

A line that contains a known defect ends with the marker BUG, which is removed before the model
sees the code. Cases without a marker are correct, so every finding in them is a false alarm.
"""

BUG = "  <<BUG"

PYTHON = {
    "average_empty": '''
def average(values: list[float]) -> float:
    """Mean of the values, or 0 when there are none."""
    return sum(values) / len(values)  <<BUG
''',
    "pagination_skips_first": '''
def page_of(items: list[str], page: int, size: int) -> list[str]:
    """Return one page. The first page is 1."""
    start = page * size  <<BUG
    return items[start : start + size]
''',
    "sql_injection": """
import sqlite3


def find_user(db: sqlite3.Connection, email: str) -> tuple | None:
    query = "SELECT id, name FROM users WHERE email = '" + email + "'"  <<BUG
    return db.execute(query).fetchone()  <<BUG
""",
    "path_traversal": '''
from pathlib import Path

UPLOADS = Path("/srv/uploads")


def read_upload(filename: str) -> bytes:
    """Return a file the user uploaded. The name comes from the request."""
    return (UPLOADS / filename).read_bytes()  <<BUG
''',
    "shared_default": """
def add_tag(tag: str, tags: list[str] = []) -> list[str]:  <<BUG
    tags.append(tag)  <<BUG
    return tags
""",
    "wrong_operator": '''
def can_edit(user: dict, document: dict) -> bool:
    """Only the owner or an admin may edit, and never a locked document."""
    return user["id"] == document["owner_id"] or user["is_admin"] and not document["locked"]  <<BUG
''',
    "missing_await": """
import asyncio


async def save(record: dict) -> None:
    await asyncio.sleep(0.1)
    print("saved", record["id"])


async def handle(record: dict) -> str:
    save(record)  <<BUG
    return "ok"
""",
    "none_dereference": '''
import re


def order_number(subject: str) -> int:
    """Order number in a subject such as "Order #123", or -1 if there is none."""
    match = re.search(r"#(\\d+)", subject)
    return int(match.group(1))  <<BUG
''',
    "mutate_while_iterating": """
def drop_expired(sessions: dict[str, float], now: float) -> None:
    for key, expires_at in sessions.items():  <<BUG
        if expires_at < now:
            del sessions[key]  <<BUG
""",
    "file_leak": """
import json


def load_settings(path: str) -> dict:
    handle = open(path)  <<BUG
    settings = json.load(handle)
    if "version" not in settings:
        raise ValueError("no version")
    handle.close()  <<BUG
    return settings
""",
    "timing_compare": """
import hashlib
import hmac


def valid_signature(secret: bytes, body: bytes, signature: str) -> bool:
    expected = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return expected == signature  <<BUG
""",
    "discount_inverted": '''
def price_after_discount(price: float, percent: float) -> float:
    """Take the given percentage off the price."""
    if not 0 <= percent <= 100:
        raise ValueError("percent must be between 0 and 100")
    return price * percent / 100  <<BUG
''',
    "off_by_one_retry": '''
import time
import urllib.request


def fetch(url: str, attempts: int = 3) -> bytes:
    """Try up to `attempts` times, then raise the last error."""
    for attempt in range(1, attempts):  <<BUG
        try:
            return urllib.request.urlopen(url, timeout=5).read()
        except OSError:
            if attempt == attempts:  <<BUG
                raise
            time.sleep(attempt)
''',
    "race_balance": '''
def withdraw(db, account_id: int, amount: int) -> bool:
    """Called by many web requests at once."""
    row = db.execute("SELECT balance FROM accounts WHERE id = ?", (account_id,)).fetchone()  <<BUG
    if row[0] < amount:
        return False
    db.execute("UPDATE accounts SET balance = ? WHERE id = ?", (row[0] - amount, account_id))  <<BUG
    db.commit()
    return True
''',
    "clean_average": '''
def average(values: list[float]) -> float:
    """Mean of the values, or 0 when there are none."""
    return sum(values) / len(values) if values else 0.0
''',
    "clean_query": """
import sqlite3


def find_user(db: sqlite3.Connection, email: str) -> tuple | None:
    return db.execute("SELECT id, name FROM users WHERE email = ?", (email,)).fetchone()
""",
    "clean_retry": '''
import time
import urllib.request


def fetch(url: str, attempts: int = 3) -> bytes:
    """Try up to `attempts` times, then raise the last error."""
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                return response.read()
        except OSError:
            if attempt == attempts:
                raise
            time.sleep(attempt)
    raise AssertionError("unreachable")
''',
    "clean_group": """
from collections import defaultdict
from collections.abc import Iterable


def by_customer(orders: Iterable[dict]) -> dict[str, list[dict]]:
    grouped: defaultdict[str, list[dict]] = defaultdict(list)
    for order in orders:
        grouped[order["customer"]].append(order)
    return dict(grouped)
""",
    "clean_sessions": """
def drop_expired(sessions: dict[str, float], now: float) -> None:
    for key in [key for key, expires_at in sessions.items() if expires_at < now]:
        del sessions[key]
""",
    "clean_signature": """
import hashlib
import hmac


def valid_signature(secret: bytes, body: bytes, signature: str) -> bool:
    expected = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), signature.encode())
""",
    "clean_dataclass": """
from dataclasses import dataclass, field


@dataclass
class Cart:
    items: dict[str, int] = field(default_factory=dict)

    def add(self, sku: str, quantity: int = 1) -> None:
        if quantity < 1:
            raise ValueError("quantity must be at least 1")
        self.items[sku] = self.items.get(sku, 0) + quantity

    def remove(self, sku: str) -> None:
        self.items.pop(sku, None)

    @property
    def count(self) -> int:
        return sum(self.items.values())
""",
    "clean_pagination": '''
def page_of(items: list[str], page: int, size: int) -> list[str]:
    """Return one page. The first page is 1."""
    if page < 1 or size < 1:
        raise ValueError("page and size must be at least 1")
    start = (page - 1) * size
    return items[start : start + size]
''',
}

TYPESCRIPT = {
    "xss_inner_html": """
export function showComment(target: HTMLElement, comment: { author: string; text: string }): void {
  target.innerHTML = `<b>${comment.author}</b>: ${comment.text}`  <<BUG
}
""",
    "missing_await_check": """
async function isAllowed(userId: string): Promise<boolean> {
  const response = await fetch(`/api/permissions/${encodeURIComponent(userId)}`)
  return response.ok
}

export async function removeProject(userId: string, projectId: string): Promise<void> {
  if (!isAllowed(userId)) {  <<BUG
    throw new Error('Not allowed')
  }
  await fetch(`/api/projects/${encodeURIComponent(projectId)}`, { method: 'DELETE' })
}
""",
    "numeric_sort": """
export function median(values: number[]): number {
  const sorted = [...values].sort()  <<BUG
  const middle = Math.floor(sorted.length / 2)
  return sorted.length % 2 ? sorted[middle]! : (sorted[middle - 1]! + sorted[middle]!) / 2
}
""",
    "zero_is_falsy": """
/** Use the given limit, or 20 when none is given. A limit of 0 means no results. */
export function resolveLimit(limit?: number): number {
  return limit || 20  <<BUG
}
""",
    "command_injection": """
import { exec } from 'node:child_process'

/** Make a thumbnail of a file the user uploaded under this name. */
export function thumbnail(filename: string, done: (error: Error | null) => void): void {
  exec(`convert uploads/${filename} -resize 200x200 thumbs/${filename}`, done)  <<BUG
}
""",
    "off_by_one_loop": """
export function longest(words: string[]): string {
  let result = ''
  for (let i = 0; i <= words.length; i++) {  <<BUG
    if (words[i]!.length > result.length) result = words[i]!  <<BUG
  }
  return result
}
""",
    "for_each_async": """
export async function uploadAll(files: File[], upload: (file: File) => Promise<void>) {
  files.forEach(async (file) => {  <<BUG
    await upload(file)
  })
  console.log('All files uploaded')
}
""",
    "date_month": """
/** Parse a date such as "2026-03-15" as local time. */
export function parseDay(text: string): Date {
  const [year, month, day] = text.split('-').map(Number)
  return new Date(year!, month!, day!)  <<BUG
}
""",
    "clean_text": """
export function showComment(target: HTMLElement, comment: { author: string; text: string }): void {
  const author = document.createElement('b')
  author.textContent = comment.author
  target.replaceChildren(author, `: ${comment.text}`)
}
""",
    "clean_median": """
export function median(values: number[]): number | undefined {
  if (values.length === 0) return undefined
  const sorted = [...values].sort((a, b) => a - b)
  const middle = Math.floor(sorted.length / 2)
  return sorted.length % 2 ? sorted[middle]! : (sorted[middle - 1]! + sorted[middle]!) / 2
}
""",
    "clean_upload": """
export async function uploadAll(files: File[], upload: (file: File) => Promise<void>) {
  await Promise.all(files.map((file) => upload(file)))
  console.log('All files uploaded')
}
""",
    "clean_limit": """
/** Use the given limit, or 20 when none is given. A limit of 0 means no results. */
export function resolveLimit(limit?: number): number {
  return limit ?? 20
}
""",
    "clean_debounce": """
export function debounce<T extends unknown[]>(action: (...args: T) => void, delay: number) {
  let timer: ReturnType<typeof setTimeout> | undefined
  return (...args: T): void => {
    clearTimeout(timer)
    timer = setTimeout(() => action(...args), delay)
  }
}
""",
}

CASES: dict[str, dict[str, str]] = {"Python": PYTHON, "TypeScript": TYPESCRIPT}
