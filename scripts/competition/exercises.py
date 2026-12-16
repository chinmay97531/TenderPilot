"""Create isolated, offline model-comparison workspaces without Git operations."""

import argparse
import hashlib
import json
import re

from evidence import ROOT

EXERCISES = {
    "A": (
        "Write a Markdown quick start for the TenderPilot sample journey. Include an "
        "H1, the /demo path, the word fictional, no login requirement, the 15 minute "
        "expiry, and a Reset demo instruction. Keep it within 80 words.",
        "guide.md",
        "# TenderPilot\n",
        """from pathlib import Path
import unittest
text=Path("guide.md").read_text().lower()
class Guide(unittest.TestCase):
 def test_route(self): self.assertIn("/demo",text)
 def test_scope(self): self.assertIn("fictional",text)
 def test_auth(self): self.assertIn("no login",text)
 def test_reset(self): self.assertIn("reset demo",text)
 def test_expiry(self): self.assertIn("15",text); self.assertIn("minute",text)
 def test_length(self):
  self.assertLessEqual(len(text.split()),80)
  self.assertTrue(text.startswith("# "))
""",
    ),
    "B": (
        "Implement deliver(events, preferences, seen) in solution.py. Events are "
        "(owner, type, key) tuples. Missing preferences enable everything. Present sets"
        " list allowed types. Return enabled events in order, only the first per "
        "(owner, key), excluding previously seen pairs. Do not mutate inputs.",
        "solution.py",
        "def deliver(events, preferences, seen):\n    raise NotImplementedError\n",
        """import unittest
from solution import deliver
class Alerts(unittest.TestCase):
 def test_isolation(self):
  events=[(1,"a","x"),(2,"a","x")]
  self.assertEqual(deliver(events*2,{},set()),events)
 def test_optout(self):
  self.assertEqual(deliver([(1,"a",1)],{1:set()},set()),[])
 def test_filtered_first(self):
  self.assertEqual(deliver([(1,"a",1),(1,"b",1)],{1:{"b"}},set()),[(1,"b",1)])
 def test_replay(self):
  events=[(1,"a",1),(1,"b",2)]
  seen={(1,1)}
  self.assertEqual(deliver(events,{},seen),events[1:])
  self.assertEqual(seen,{(1,1)})
  self.assertEqual(len(events),2)
""",
    ),
    "C": (
        "Optimize latest(db) in solution.py for SQLite. Keep all watches and return "
        "(owner,tender,latest_revision_id) ordered by owner then tender. Break equal "
        "timestamps by highest revision id. Use one read statement and the revisions "
        "index. No schema changes, writes or global caches.",
        "solution.py",
        """def latest(db):
    return [(u,t,db.execute("select max(id) from revisions where tender=?",(t,)).fetchone()[0])
            for u,t in db.execute("select owner,tender from watches")]
""",
        '''import sqlite3, unittest
from solution import latest
class Watches(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(":memory:")
  self.db.executescript("""create table watches(owner int,tender int);
  create table revisions(id int primary key,tender int,stamp int);
  create index by_tender on revisions(tender,stamp desc,id desc);
  insert into watches values(2,1),(1,2),(1,1);
  insert into revisions values(5,1,2),(8,1,2),(9,1,1);""")
  self.queries=[]
  self.db.set_trace_callback(self.queries.append)
 def test_values(self): self.assertEqual(list(latest(self.db)),[(1,1,8),(1,2,None),(2,1,8)])
 def test_cost(self):
  self.db.executemany("insert into watches values(?,1)",[(n,) for n in range(3,10003)])
  self.queries.clear()
  self.assertEqual(len(list(latest(self.db))),10003)
  self.assertEqual(len(self.queries),1)
  plan=str(self.db.execute("explain query plan "+self.queries[0]).fetchall())
  self.assertIn("by_tender",plan)
 def test_fresh(self):
  list(latest(self.db))
  self.db.execute("insert into revisions values(2,2,1)")
  self.assertIn((1,2,2),list(latest(self.db)))
''',
    ),
}
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("trial")
    trial = parser.parse_args().trial
    if not re.fullmatch("[a-zA-Z0-9_-]{1,32}", trial):
        parser.error("Use a short anonymous run label")
    for key, (prompt, target, start, suite) in EXERCISES.items():
        folder = ROOT / ".verification/comparisons" / trial / key
        if folder.resolve() != folder:
            raise ValueError("Linked path")
        folder.mkdir(exist_ok=False, parents=True)
        files = {
            target: start,
            "test_case.py": suite,
            "prompt.txt": prompt
            + " Edit only "
            + target
            + ". Run python3 -m unittest -v. Report iterations and unresolved issues. No network, "
            "external files or Git changes.",
        }
        for name, body in files.items():
            (folder / name).write_text(body)
        print(key, hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest())
