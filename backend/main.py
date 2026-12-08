
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes.search import router as search_router
from api.routes.discovery import router as discovery_router
from api.routes.documents import router as documents_router
from api.routes.downloads import router as downloads_router
from api.routes.processing import router as processing_router
from api.routes.table_details import router as table_details_router
from api.routes.research_gap import router as research_gap_router
from api.routes.quick_tools import router as quick_tools_router


app = FastAPI(
    title="TopicDoc Finder API",
    description="Research paper discovery and semantic retrieval API.",
    version="1.0.0",
)


# CORS configuration for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Semantic Search API
app.include_router(
    search_router,
    prefix="/api/search",
    tags=["Research Search"],
)


# Multi-source Discovery API
app.include_router(
    discovery_router,
    prefix="/api/discovery",
    tags=["Research Paper Discovery"],
)


# Document Management API
app.include_router(
    documents_router,
    prefix="/api/documents",
    tags=["Document Management"],
)


# PDF Downloads API
app.include_router(
    downloads_router,
    prefix="/api/downloads",
    tags=["PDF Downloads"],
)


# Document Processing API
app.include_router(
    processing_router,
    prefix="/api/processing",
    tags=["Document Processing"],
)

app.include_router(
    table_details_router,
    prefix="/api/tables",
    tags=["Table Details"],
)


# Root endpoint
@app.get("/")
def home():
    return {
        "message": "Welcome to TopicDoc Finder API",
        "status": "running",
        "docs": "/docs",
    }


# Health Check
@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }


# Research Gap Configuration API
app.include_router(
    research_gap_router,
    prefix="/api/research-gap",
    tags=["Research Gap Analysis"],
)

app.include_router(
    quick_tools_router,
    prefix="/api/v1/quick-tools",
    tags=["Quick Tools"],
)
