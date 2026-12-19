# FixIt Hub

Home maintenance service request platform — **IT7405 Web Development with Non-Relational Databases** individual project by **Nawar Alzowairi**.

Built with **Django 5.2** (server side), **MongoDB** (non-relational database, via the official `django-mongodb-backend`) and **Bootstrap 5.3** with HTML/CSS (client side).

## Functionalities
1. **Provider catalogue** – search, filter by category/city, sort, paginate; staff create/edit/delete providers.
2. **Service requests** – customers create (with embedded address), view, edit while pending, cancel and delete requests.
3. **Provider workflow** – accept/reject, cost estimate, in progress, completed; embedded status history; invalid transitions blocked.
4. **Reviews & analytics** – one review per completed job (embedded), recalculated provider rating, aggregation-pipeline analytics and a DB insights page with `explain("executionStats")`.

## Run it
Requires Python 3.10+ and MongoDB running on `mongodb://localhost:27017/`.

```bash
python -m venv venv
venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data --reset --bulk 1500
python manage.py runserver
```
Open http://127.0.0.1:8000/

| Role | Username | Password |
|------|----------|----------|
| Customer | `nawar` | `Demo@12345` |
| Provider | `aquafix` | `Demo@12345` |
| Staff / admin | `admin` | `Admin@12345` |

Other commands: `python manage.py crud_demo`, `python manage.py explain_queries --raw`, `python manage.py test services`.

## Documents
- `docs/IT7405_Project_Report_Nawar_Alzowairi.docx` – project report
- `docs/README_How_to_Run.docx` – detailed run instructions
