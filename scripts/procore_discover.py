"""List what the Procore Analytics data share contains: table and column names only.

Prints no row data, because Actions logs on a public repo are public.
Run by .github/workflows/procore-discover.yml.
"""
import re
import sys

import delta_sharing

profile = sys.argv[1]
client = delta_sharing.SharingClient(profile)
tables = client.list_all_tables()
print(f"{len(tables)} tables in the share")
for t in tables:
    print(f"  {t.share}.{t.schema}.{t.name}")

# Columns for the tables the work-ahead board could use.
WANT = re.compile(r"project|contract|prime|invoice|requisition|department|budget|commitment", re.I)
for t in tables:
    if not WANT.search(t.name):
        continue
    url = f"{profile}#{t.share}.{t.schema}.{t.name}"
    try:
        cols = list(delta_sharing.load_as_pandas(url, limit=1).columns)
    except Exception as e:  # keep going if one table fails
        print(f"\n{t.name}: could not read columns ({type(e).__name__})")
        continue
    print(f"\n{t.schema}.{t.name} ({len(cols)} columns)")
    for c in cols:
        print(f"  {c}")
