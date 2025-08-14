#!/usr/bin/env python3
"""
Simple script to run the Event Poster Processing API.
"""

import os
import sys
import uvicorn
from dotenv import load_dotenv
from config import Config

def main():
    """Main function to run the application."""
    # Load environment variables
    load_dotenv()
    
    # Validate configuration
    if not Config.validate_config():
        print("Warning: Some required API keys are missing.")
        print("Please check your .env file and ensure the following are set:")
        print("- GOOGLE_API_KEY")
        print("- REPLICATE_API_TOKEN")
        print()
        print("You can still run the application, but some features may not work.")
        response = input("Continue anyway? (y/N): ")
        if response.lower() != 'y':
            sys.exit(1)
    
    # Get configuration
    host = os.getenv('HOST', '0.0.0.0')
    port = int(os.getenv('PORT', 8000))
    reload = os.getenv('RELOAD', 'false').lower() == 'true'
    log_level = os.getenv('LOG_LEVEL', 'info')
    
    print(f"Starting Event Poster Processing API...")
    print(f"Host: {host}")
    print(f"Port: {port}")
    print(f"Reload: {reload}")
    print(f"Log Level: {log_level}")
    print()
    print("API Documentation: http://localhost:8000/docs")
    print("Health Check: http://localhost:8000/health")
    print()
    
    # Run the application
    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=reload,
        log_level=log_level,
        access_log=True
    )

if __name__ == "__main__":
    main()