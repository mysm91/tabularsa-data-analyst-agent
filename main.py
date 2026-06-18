"""Main entry point for the Tabularsa Data Analyst application."""

import sys
import uvicorn
import config

def main():

    print("=" * 60)
    print("🚀 Starting Tabularsa Data Analyst Web Server")
    print("=" * 60)
    print(f"Server: http://{config.APP_HOST}:{config.APP_PORT}")
    print(f"Database: {config.DB_HOST}:{config.DB_PORT}/{config.DB_NAME}")
    
    # FIX: Pass "agent:app" as a string instead of the imported object
    uvicorn.run(
        "agent:app",
        host=config.APP_HOST,
        port=config.APP_PORT,
        reload=config.APP_RELOAD
    )

if __name__ == "__main__":
    main()