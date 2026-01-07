from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class Settings(BaseSettings):
    mongodb_url: str = "mongodb+srv://anishchaulagain2058_db_user:VGwfBB8IZW1Lre2z@chatapp-cluster-0.yfr2ymq.mongodb.net/"
    database_name: str = "chatapp"
    jwt_secret_key: str = "your-secret-key-change-in-production-use-strong-random-key"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    admin_email: str = "admin@example.com"
    admin_password: str = "admin123"
    admin_username: str = "admin"
    
    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="ignore"  # Ignore extra environment variables
    )


settings = Settings()

