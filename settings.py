import json

def load_settings():
    try:
        with open("config/settings.json", "r") as file:
            return json.load(file)
    except Exception as e:
        print(f"Error loading settings.json: {e}")
        return {}
