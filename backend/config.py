from pydantic_settings import BaseSettings
from dotenv import dotenv_values

# Load environment variables explicitly from the .env file
# This helps ensure Python reads the latest changes
config_values = dotenv_values(".env")

class Settings(BaseSettings):
    # App Settings
    PROJECT_NAME: str = config_values.get("PROJECT_NAME", "UniSched API")
    DEBUG: bool = config_values.get("DEBUG", "True").lower() == "true"

    # Database Settings
    MONGO_DATABASE_URL: str = config_values.get("MONGO_DATABASE_URL")

    # Email Settings (MUST MATCH .env)
    MAIL_USERNAME: str = config_values.get("MAIL_USERNAME")
    MAIL_PASSWORD: str = config_values.get("MAIL_PASSWORD")
    MAIL_FROM: str = config_values.get("MAIL_FROM")
    
    # Defaults should match your needs, but main.py uses hardcoded values now.
    MAIL_PORT: int = int(config_values.get("MAIL_PORT", 465))
    MAIL_SERVER: str = config_values.get("MAIL_SERVER", "smtp.gmail.com")
    MAIL_STARTTLS: bool = config_values.get("MAIL_STARTTLS", "False").lower() == "true"
    MAIL_SSL_TLS: bool = config_values.get("MAIL_SSL_TLS", "True").lower() == "true"

    # Security / JWT Token Settings
    JWT_SECRET_KEY: str = config_values.get("JWT_SECRET_KEY", "your_super_secret_key_here")
    JWT_ALGORITHM: str = config_values.get("JWT_ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(config_values.get("ACCESS_TOKEN_EXPIRE_MINUTES", 1440)) # 1 day

# Create a single instance of the settings to be imported by other files
settings = Settings()
