"""Old code from February 2025, left as it was. It is not used by the bot and does not run on its own."""
from random_user_agent.user_agent import UserAgent
from random_user_agent.params import SoftwareName, OperatingSystem

software_names = [SoftwareName.CHROME.value]
operating_systems = [OperatingSystem.WINDOWS.value, OperatingSystem.LINUX.value]
user_agent_rotator = UserAgent(software_names=software_names, operating_systems=operating_systems, limit=100)

def get_random_user_agent():
    return user_agent_rotator.get_random_user_agent()
