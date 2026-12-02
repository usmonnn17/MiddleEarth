# Chronicles of Arda: Middle-earth & Beyond

An interactive Middle-earth lore encyclopedia and custom SVG map paired with a lightweight FastAPI backend for user authentication, profile customization, and saved map bookmarks.

## Features

- **Interactive SVG Map of Middle-earth**: Explore 20 clickable landmarks across Eriador, Gondor, Mordor, sunken Númenor, and Valinor with zoom/pan controls, hover tooltips, and toggleable layers (*Realms & Regions*, *Landmarks*, *Roads & Fellowship Path*, and *The Straight Road*).
- **Middle-earth Lore Compendium**:
  - **Ages of Arda**: Interactive timeline from the Years of the Trees to the Fourth Age.
  - **The Five Wizards (Istari)**: Detailed profiles and quick-reference table for Gandalf, Saruman, Radagast, Alatar, and Pallando.
  - **Gondor & Arnor**: Tabbed and side-by-side comparison of the Realms in Exile, plus Key Relics & Symbols.
  - **Númenor & The Undying Lands**: Lore on Westernesse, the Akallabêth, Valinor, and the Straight Road.
  - **Rings of Power & Free Peoples**: Quick breakdowns of the Rings and the peoples of Middle-earth.
- **Live Global Search**: Jump directly to any landmark, wizard, age, or realm from the header search bar.
- **User Accounts & Keeper's Sanctum (FastAPI + SQLite)**:
  - Secure registration, login, and logout using salted PBKDF2-HMAC-SHA256 password hashing and `HttpOnly` session cookies.
  - Personal User Page to customize your Sworn Realm, Title, and Bio.
  - Save and manage bookmarked landmarks directly from the interactive map.

## Project Structure

```text
.
├── app.py                        # FastAPI server, auth, and SQLite database logic
├── middle_earth_chronicles.html  # Single-file frontend (HTML, Tailwind CSS, SVG Map, JS)
├── arda_users.db                 # Auto-generated SQLite database (created on first run)
└── README.md                     # Project documentation
```

## Quick Start

1. **Install dependencies**:
   ```bash
   pip install fastapi uvicorn
   ```

2. **Run the FastAPI server**:
   ```bash
   uvicorn app:app --reload
   ```

3. **Open in your browser**:
   Visit `http://127.0.0.1:8000` (interactive API docs are available at `http://127.0.0.1:8000/docs`).

> **Note:** Opening `middle_earth_chronicles.html` directly without FastAPI still works in a local browser preview mode using `localStorage`.

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Serves `middle_earth_chronicles.html` |
| `POST` | `/api/register` | Creates a new user account and starts a session |
| `POST` | `/api/login` | Authenticates a user and sets the session cookie |
| `POST` | `/api/logout` | Clears the active session and cookie |
| `GET` | `/api/me` | Returns the currently logged-in user |
| `PUT` | `/api/profile` | Updates the user's Sworn Realm, Title, and Bio |
| `POST` | `/api/bookmarks/toggle` | Adds or removes a map landmark from bookmarks |