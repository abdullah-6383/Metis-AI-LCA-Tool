#!/usr/bin/env python3
import os
import sys
import subprocess

# Add the sihml directory to the Python path
sihml_dir = os.path.join(os.path.dirname(__file__), 'sihml')
sys.path.insert(0, sihml_dir)

# Change to the sihml directory
os.chdir(sihml_dir)

# Start the FastAPI server
if __name__ == "__main__":
    try:
        # Run uvicorn server directly
        import uvicorn
        print("🚀 Starting FastAPI server for LCA prediction...")
        uvicorn.run("main_api:app", host="127.0.0.1", port=8001, reload=False)
    except ImportError:
        print("❌ uvicorn not installed. Please run: pip install uvicorn")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error starting API server: {e}")
        sys.exit(1)