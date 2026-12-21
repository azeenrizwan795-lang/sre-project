# PRD Assessment Agent

A Streamlit web app that **validates and verifies** Product Requirements Documents (PRDs) using an LLM via [OpenRouter](https://openrouter.ai). It scores a PRD across eight verification/validation categories, detects conflicts, ambiguities, and scope creep, and returns a color-coded verdict plus exportable Markdown/JSON/PDF reports.

## Tech stack
- **Python 3.10+**, Streamlit (UI)
- OpenAI SDK pointed at OpenRouter (`https://openrouter.ai/api/v1`) for the LLM; `requests` available
- pdfplumber (PDF, with PyPDF2 fallback), python-docx (DOCX), plain-text decoding (TXT/MD)
- Plotly (radar + gauge charts), fpdf2 (PDF export), jsonschema (strict output validation)
- python-dotenv (configuration)

## Project structure
```
prd_analyzer/
├── app.py                      # Streamlit UI (dark theme, tabs, charts, exports)
├── requirements.txt            # Python dependencies
├── README.md                   # this file
├── .env.example                # copy to .env and fill in your keys
├── .streamlit/
│   └── config.toml             # Streamlit dark theme
├── utils/
│   ├── __init__.py
│   ├── prompts.py              # persona, rubric, scoring config, JSON schema
│   ├── document_parser.py      # PDF/DOCX/TXT extraction, PRD heuristics, section splitter
│   ├── analyzer.py             # OpenRouter client, prompts, retries, JSON validation/repair, chunking
│   └── report.py               # scoring, verdict, charts, Markdown/JSON/PDF exports
├── samples/
│   └── flawed_prd.md           # realistic PRD with 7 planted flaws
└── docs/
    └── TUTORIAL.md             # BSSE student guide + iteration log + demo outline
```

## Setup
1. Clone/copy this folder, then:
   ```powershell
   pip install -r requirements.txt
   ```
2. Create `.env` from `.env.example` and add your OpenRouter API key:
   ```powershell
   copy .env.example .env
   # edit .env and set OPENROUTER_API_KEY=sk-or-v1-...
   ```
   You can also paste the key directly in the app sidebar (it overrides `.env`).
3. Run the app:
   ```powershell
   streamlit run app.py
   ```
4. Open `http://localhost:8501`.

## How to use
1. Paste a PRD or upload a PDF/DOCX/TXT/MD file (or click **"Load sample PRD"** to test with the intentionally flawed sample).
2. Choose the model (default `nvidia/nemotron-3.5-lightning:free`) and toggle analysis checks in the sidebar.
3. Click the gradient **Analyze PRD** button.
4. Review the verdict banner, gauge, radar chart, category scores, and the five result tabs (Completeness, Consistency, Ambiguity, Value Alignment, All Findings).
5. Filter findings by severity/category, then download the report as Markdown, JSON, or PDF.

## Verdict logic (computed in code, not by the LLM)
- **Ready for Engineering Handoff**: overall >= 8 and zero Critical findings
- **Needs Product Refinement**: overall 5–7.9, or any fixable Critical finding
- **Major Gaps / Re-scope Required**: overall < 5, or 3+ Critical findings

## Edge cases handled
Empty/too-short input, scanned/image-only PDFs (clear error), very long PRDs (section chunking + merge), non-PRD documents (warning), missing API key, API timeout/rate limit (exponential backoff + retry), malformed JSON (up to 2 repair-prompt retries), non-English text.

## License
MIT