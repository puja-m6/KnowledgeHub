from fastapi import FastAPI
from src.knowledgehub.api.routes.knowledge import router
from src.knowledgehub.api.routes import cases, claims, reviews


app = FastAPI(title="KnowledgeHub")
app.include_router(router)
app.include_router(claims.router)
app.include_router(reviews.router)
app.include_router(cases.router)
