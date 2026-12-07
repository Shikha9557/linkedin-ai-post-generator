# LinkedIn AI Post Generator

An AI-powered web application that helps users generate professional LinkedIn posts using Google's Gemini API.

## 🚀 Features

- Generate LinkedIn posts from user-provided bullet points or ideas.
- Customize the tone of generated posts.
- Choose the desired post length.
- Control emoji usage.
- Simple and user-friendly interface.

## 🛠️ Tech Stack

**Frontend**
- React.js
- Vite
- JavaScript
- Axios

**Backend**
- Python
- FastAPI
- Pydantic

**AI Integration**
- Google Gemini API

## 📁 Project Structure

```text
linkedin-ai-post-generator/
├── frontend/
├── backend/
├── .gitignore
└── README.md
```

*Note: Update this structure to match your actual project folders and files.*

## ⚙️ Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/linkedin-ai-post-generator.git
cd linkedin-ai-post-generator
```

### 2. Backend Setup

```bash
cd backend
python -m venv venv
```

Activate the virtual environment:

**Windows**
```bash
venv\Scripts\activate
```

Install dependencies (after ensuring your requirements.txt is populated):

```bash
pip install -r requirements.txt
```

Create a `.env` file in the backend directory:

```env
GEMINI_API_KEY=your_api_key_here
```

Start the backend using the actual FastAPI entry point in your project. For example, if it is `main.py`:

```bash
uvicorn main:app --reload
```

### 3. Frontend Setup

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

## 🔐 Environment Variables

The application requires a Google Gemini API key.

- Store the key in your local `.env` file.
- Never commit API keys or other secrets to GitHub.

## 👩‍💻 Author

**Shikha Shakya**

- GitHub: https://github.com/Shikha9557
- LinkedIn: https://www.linkedin.com/in/shikha-shakya-a4b793327/

## 📌 Project Status

Developed as an AI-powered application for generating customized LinkedIn content.