# EngineeringCalcWeb — Advanced Admin

## Windows local setup
1. Extract this folder.
2. Open the folder in VS Code.
3. Terminal: `python -m venv .venv`
4. `.venv\\Scripts\\activate`
5. `pip install -r requirements.txt`
6. Copy `.env.example` to `.env`; set your SECRET_KEY and (optionally) OpenAI key.
7. Run `python app.py`
8. Open http://127.0.0.1:5000

## Existing database
The included `data.sqlite3` was copied from the supplied project. Existing accounts, role values, and stored items are retained. This app intentionally does not expose role-change controls. User accounts can be deleted from the admin list; the active admin cannot delete itself.

## Admin content editor
- Formula: title, formula string, units, explanation—no JSON.
- Quiz: question, four answer choices, correct answer and explanation.
- Attachments/reference: editable table grid; add rows and columns in the browser.
- Calculators: built-in gear/shaft/bearing/spring or custom calculator. For custom, define input fields and expression using field keys `x1`, `x2` etc. Example: `x1*x2/2`. Expression parser only accepts arithmetic, not Python code.
- Site background and title from Settings.

AI image solver requires an API key. Usage may be billed. Do not share API keys or commit `.env`.

## Gear transmission section
The home page now has a dedicated `/gears` section with five separate educational calculators:
- Worm gear
- Spur gear (straight teeth)
- Helical gear
- Bevel gear
- Rack and pinion (rotary-to-linear motion)

The displayed formulas are simplified introductory calculations. Verify assumptions, standards, strength, and tolerances before using results for real design or manufacture.
