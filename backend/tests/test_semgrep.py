"""Every rule must report the lines marked HERE and nothing else."""

import os
import re
import tempfile
from collections.abc import Iterator

import pytest

from prism.analysis import semgrep
from prism.analysis.source import SourceFile

pytestmark = pytest.mark.semgrep

TYPESCRIPT = {
    "html-from-variable": """
el.innerHTML = `<b>${name}</b>`  // HERE
el.innerHTML = '<b>' + name  // HERE
el.insertAdjacentHTML('beforeend', `<i>${name}</i>`)  // HERE
document.write('<p>' + name)  // HERE
el.innerHTML = ''
el.innerHTML = `<b>fixed</b>`
el.textContent = `<b>${name}</b>`
""",
    "code-from-variable": """
eval(text)  // HERE
const f = new Function('a', body)  // HERE
eval('1 + 1')
JSON.parse(text)
""",
    "shell-command-from-variable": """
import { exec, execFile, execSync } from 'node:child_process'
exec(`convert ${name}`, done)  // HERE
execSync('rm ' + name)  // HERE
exec('ls')
execFile('convert', [name], done)
pattern.exec(`x${name}`)
""",
    "sql-from-variable": """
db.query(`SELECT * FROM users WHERE id = ${id}`)  // HERE
db.query("SELECT * FROM users WHERE name = '" + name + "'")  // HERE
db.query('SELECT * FROM users WHERE id = $1', [id])
db.query('SELECT * FROM users')
api.get(`/users/${id}`)
map.get('Update ' + name)
""",
    "certificate-check-off": """
const agent = new https.Agent({ keepAlive: true, rejectUnauthorized: false })  // HERE
process.env.NODE_TLS_REJECT_UNAUTHORIZED = '0'  // HERE
const other = new https.Agent({ rejectUnauthorized: true })
""",
    "async-for-each": """
files.forEach(async (file) => {  // HERE
  await upload(file)
})
files.forEach((file) => log(file))
await Promise.all(files.map(async (file) => { await upload(file) }))
""",
    "loop-past-the-end": """
for (let i = 0; i <= words.length; i++) {
  if (words[i].length > 3) count++  // HERE
}
for (let i = 0; i <= words.length; i++) {
  if (i < words.length) { use(words[i]) }
}
for (let i = 0; i < words.length; i++) {
  use(words[i])
}
for (let i = 0; i <= words.length; i++) {
  gaps.push(i)
}
""",
    "signature-compared-with-equals": """
const mac = crypto.createHmac('sha256', key).update(body).digest('hex')
if (mac === header) accept()  // HERE
if (crypto.timingSafeEqual(Buffer.from(mac), Buffer.from(header))) accept()
""",
}
PYTHON = {
    "python-signature-compared-with-equals": """
import hmac
def check(key, body, header):
    mac = hmac.new(key, body, "sha256").hexdigest()
    if len(mac) != len(header):
        return False
    return mac == header  # HERE
def fine(key, body, header):
    mac = hmac.new(key, body, "sha256").hexdigest()
    return hmac.compare_digest(mac, header)
""",
    "python-dict-changed-in-loop": """
for key, value in cache.items():  # HERE
    if value < now:
        del cache[key]
for key, value in list(cache.items()):
    if value < now:
        del cache[key]
for key in cache:
    if key == wanted:
        del cache[key]
        break
for key, value in cache.items():
    del other[key]
""",
    "python-jwt-not-verified": """
import jwt
jwt.decode(token, options={"verify_signature": False})  # HERE
jwt.decode(token, key, algorithms=["HS256"])
""",
}


def source(path: str, language: str, code: str) -> SourceFile:
    lines = code.split("\n")
    return SourceFile(path, language, code, lines, frozenset(range(1, len(lines) + 1)))


async def test_rules() -> None:
    cases = [("TypeScript", ".ts", TYPESCRIPT), ("JavaScript", ".js", TYPESCRIPT)]
    cases.append(("Python", ".py", PYTHON))
    files, expected = [], {}
    for language, ending, rules in cases:
        for rule, code in rules.items():
            path = f"some folder/{rule}{ending}"
            files.append(source(path, language, code))
            expected[path] = [
                (rule, number)
                for number, line in enumerate(code.split("\n"), 1)
                if line.endswith("HERE")
            ]
    report = await semgrep.check(files)
    found = {
        file.path: sorted((i.rule, i.start_line) for i in report.issues.get(file.path, []))
        for file in files
    }
    assert found == expected
    assert report.incomplete == set()
    rules_in_file = re.findall(r"^  - id: (\S+)$", semgrep.RULES.read_text("utf-8"), re.MULTILINE)
    assert set(rules_in_file) == {*TYPESCRIPT, *PYTHON}


@pytest.fixture
def short_folder() -> Iterator[str]:
    """Semgrep fails on Windows in folders with very long paths, such as pytest's own."""
    with tempfile.TemporaryDirectory(prefix="t") as folder:
        yield folder


async def test_code_cannot_silence_or_configure_semgrep_and_leaves_no_files(
    monkeypatch: pytest.MonkeyPatch, short_folder: str
) -> None:
    monkeypatch.setattr(tempfile, "tempdir", short_folder)
    files = [
        source(".semgrepignore.ts", "TypeScript", "*"),
        source("../../evil.tsx", "TypeScript", "eval(x) // nosemgrep\nconst a = <b>hi</b>"),
        source("broken.ts", "TypeScript", "function ( {{{ eval(x)"),
    ]
    report = await semgrep.check(files)
    assert [i.rule for i in report.issues["../../evil.tsx"]] == ["code-from-variable"]
    assert "broken.ts" in report.incomplete
    assert os.listdir(short_folder) == []


async def test_nothing_to_check() -> None:
    assert (await semgrep.check([])).issues == {}
