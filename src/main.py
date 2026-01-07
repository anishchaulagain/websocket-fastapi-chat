from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from src.database import connect_to_mongo, close_mongo_connection
from src.routes import auth, users, chat, websocket
from src.seed import seed_admin

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await connect_to_mongo()
    await seed_admin()
    yield
    # Shutdown
    await close_mongo_connection()

app = FastAPI(
    title="Chat App API",
    description="Real-time chat application with WebSocket support",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(chat.router)
app.include_router(websocket.router)

@app.get("/")
async def root():
    return {"message": "Chat App API", "version": "1.0.0"}

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

