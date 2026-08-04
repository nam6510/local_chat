# Copilot Instructions

- This repository currently contains a single Python script: `app.py`.
- The script uses `google.generativeai` to talk to a Gemini model.
- The key runtime flow is:
  1. import `google.generativeai` and `os`
  2. configure `genai` with an API key from `os.environ`
  3. instantiate `genai.GenerativeModel('gemini-1.5-flash')`
  4. call `model.generate_content(...)`
  5. print `response.text`

- Preserve the environment-driven secret handling. The current code reads the API key via `os.environ[...]`, so do not replace this with a hardcoded credential.
- There is no build or test harness in this repo. The primary execution command is:
  - `python app.py`
- If you need to add dependency management, prefer a minimal `requirements.txt` or `pyproject.toml` for `google-generativeai`.

- Fixes should be small and explicit:
  - correct environment variable naming if it appears incorrect
  - keep the model selection logic centered around `genai.GenerativeModel('gemini-1.5-flash')`
  - avoid introducing unrelated frameworks or architecture

- Since this repo is minimal, focus on making `app.py` runnable and maintainable rather than adding extra layers.
- Ask the user if they want a more structured project layout (virtualenv, requirements, README) before changing the repository shape.
