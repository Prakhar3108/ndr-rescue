"""Quick look at how the rules read a message:  python -m evals.nlu_probe "kal shaam ko bhej do" """

import sys
from datetime import date

from app.nlu.understand import understand

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for text in sys.argv[1:]:
        f = understand(text, date(2026, 12, 23))
        print(f"{text}\n  lang={f.language} leftover={f.leftover} unsure={f.unsure} {f.summary()}"
              + (f"\n  address={f.address}" if f.address else ""))
