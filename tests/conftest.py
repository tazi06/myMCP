
import os

TEST_TOKEN = "test-token-" + "a" * 40
LIMITED_TOKEN = "limited-token-" + "b" * 40

os.environ["MCP_AUTH_TOKEN"] = TEST_TOKEN
os.environ["MCP_LIMITED_TOKEN"] = LIMITED_TOKEN
