- **Add `scripts/screen-pdf.py` to screen PDFs for text addressed to an AI agent or reviewer.**
  The script runs three stages (PyMuPDF white/near-white and sub-2 pt hidden-text detection, a
  deterministic keyword prefilter, and a local Ollama guardian classifier using `logprobs`), prints
  one TSV row per flagged passage capped at 300 characters without modifying inputs or blocking,
  refuses non-localhost Ollama URLs, and includes a cold-process `--measure` mode that reports
  false alarms, seeded hits, time per chunk, and a one-line verdict against the false-alarm
  (`< 1%`) and seeded-hit (`> 90%`) bounds.
