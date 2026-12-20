# Nestmate frontend

Static demo frontend: landing page, sign-up, Home, Swipe, Chats, Rooms, Tiffin and Flat screens.
All data is sample data, and there is no backend yet.

## Run
Open `index.html` in a browser, or serve the folder:

    npx serve .

## Files
- `index.html`: page shell
- `styles.css`: all styling (purple, lime and green palette, bento tiles)
- `app.js`: app state, monster illustrations (inline SVG), landing page and all screens

## Next steps toward the proposed stack
Move screens into React components, replace sample data with API calls (Express + PostgreSQL), and use Socket.IO for chat.
