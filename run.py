"""Start only on loopback. Loading the server is an explicit user action."""
if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    import uvicorn
    from aftercare.api import create_app

    uvicorn.run(create_app(), host="127.0.0.1", port=8765)
