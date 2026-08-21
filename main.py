from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import httpx
import os
from datetime import datetime
import json

app = FastAPI(title="PromptVault Shopstar Sync")

# CORS for your shop agent
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SHOPSTAR_API_KEY = os.getenv("SHOPSTAR_API_KEY")
SHOPSTAR_STORE_ID = os.getenv("SHOPSTAR_STORE_ID", "prompvault-ai")

# Simple in-memory cache (replace with Redis in production)
products_cache = {"products": [], "last_sync": None}


async def fetch_shopstar_products():
    """Fetch products from Shopstar API"""
    if not SHOPSTAR_API_KEY:
        raise HTTPException(status_code=500, detail="SHOPSTAR_API_KEY not configured")
    
    headers = {"Authorization": f"Bearer {SHOPSTAR_API_KEY}"}
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            # Try the correct Shopstar API endpoint
            response = await client.get(
                f"https://app.shopstar.io/api/v1/stores/{SHOPSTAR_STORE_ID}/products",
                headers=headers
            )
            response.raise_for_status()
            return response.json()
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Shopstar API error: {str(e)}")


@app.get("/")
async def root():
    """Health check"""
    return {
        "status": "running",
        "service": "PromptVault Shopstar Sync API",
        "endpoints": [
            "/sync",
            "/products",
            "/health"
        ]
    }


@app.get("/health")
async def health():
    """Health check for monitoring"""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}


@app.post("/sync")
async def sync_products():
    """Manually trigger product sync from Shopstar"""
    try:
        shopstar_data = await fetch_shopstar_products()
        
        # Transform Shopstar data to standard format
        products = []
        if "data" in shopstar_data:
            for item in shopstar_data["data"]:
                products.append({
                    "id": item.get("id"),
                    "name": item.get("name"),
                    "description": item.get("description"),
                    "price": item.get("price"),
                    "currency": item.get("currency", "USD"),
                    "image_url": item.get("image_url"),
                    "url": item.get("checkout_url"),
                    "sku": item.get("sku"),
                    "status": item.get("status", "active")
                })
        
        # Update cache
        products_cache["products"] = products
        products_cache["last_sync"] = datetime.now().isoformat()
        
        return {
            "status": "success",
            "synced_count": len(products),
            "last_sync": products_cache["last_sync"],
            "products": products
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/products")
async def get_products(refresh: bool = False):
    """Get cached products, optionally refresh"""
    if refresh or not products_cache["products"]:
        return await sync_products()
    
    return {
        "status": "cached",
        "count": len(products_cache["products"]),
        "last_sync": products_cache["last_sync"],
        "products": products_cache["products"]
    }


@app.get("/products/{product_id}")
async def get_product(product_id: str):
    """Get specific product by ID"""
    for product in products_cache["products"]:
        if product["id"] == product_id:
            return {"status": "success", "product": product}
    
    raise HTTPException(status_code=404, detail=f"Product {product_id} not found")


# Vercel serverless compatibility
from fastapi.routing import APIRoute

def use_route_names_as_operation_ids(app: FastAPI) -> None:
    """Customize operation IDs for OpenAPI"""
    for route in app.routes:
        if isinstance(route, APIRoute):
            route.operation_id = route.name

use_route_names_as_operation_ids(app)
