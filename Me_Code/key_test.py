import os
API_KEY = os.environ.get("CENSUS_API_KEY")

if not API_KEY: 
    print("No key found. Run the export line in Terminal first.")
else:
    print("Key found! It has", len(API_KEY), "characters.")