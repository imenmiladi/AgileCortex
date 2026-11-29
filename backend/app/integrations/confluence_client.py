import os
import re
import html
from dotenv import load_dotenv
import requests
load_dotenv()

url = os.getenv("CONFLUENCE_URL").rstrip("/")
username = os.getenv("ATLASSIAN_EMAIL")
password = os.getenv("ATLASSIAN_API_TOKEN")
space = os.getenv("CONFLUENCE_SPACE_KEY")

def _escape_cql(value:str) -> str:
    return value.replace("\\","\\\\").replace('"','\\"')

def search_confluence_docs(query_text:str = "" , space_key: str | None = None) -> list [dict] :

    target_space = space_key if space_key is not None else space


    result = []
    parts = ['type = "page"']
    if target_space:
        parts.append(f'space = "{_escape_cql(target_space)}"')
    if query_text:
        parts.append(f'text ~ "{_escape_cql(query_text)}"')

    cql = " AND ".join(parts)

    response = requests.get(
        f"{url}/wiki/rest/api/search",
        params={
            "cql":cql,
            "limit":25,
            "expand":"content.space,content.version"
        },
        auth=(username,password),
        headers={"Accept":"application/json"},
        timeout=30
    )

    response.raise_for_status()

    data = response.json()
    for item in data.get("results",[]):
        content = item.get("content", item)
        result.append({"id":content.get("id"),"title": content.get("title"),"space_key": content.get("space", {}).get("key")})

    return result
def list_confluence_page_ids(space_key: str | None = None , page_size: int =50) -> list[str]:
    target_space = space_key if space_key is not None else space
    if not target_space:
        raise ValueError("CONFLUENCE_SPACE_KEY must be provided")
    page_ids: list[str] = []
    start = 0

    while True:
        response = requests.get(
            f"{url}/wiki/rest/api/content",
            params={
                "spaceKey":target_space,
                "type":"page",
                "status":"current",
                "start":start,
                "limit": page_size
            },
            auth=(username,password),
            headers={"Accept":"application/json"},
            timeout=30
        )
        response.raise_for_status()
        payload = response.json()
        results = payload.get("results",[])

        for item in results:
            if item.get("id"):
                page_ids.append(str(item["id"]))
        if len(results) < page_size:
            break
        start += page_size
    return page_ids

def fetch_confluence_page_content(page_id:str,*,include_html=False) -> dict:
    response = requests.get(
        f"{url}/wiki/rest/api/content/{page_id}",
        params={"expand":"body.storage,space,version"},
        auth=(username,password),
        headers={"Accept":"application/json"},
        timeout=30
    )
    response.raise_for_status()

    data = response.json()
    storage_html = data.get("body",{}).get("storage",{}).get("value","")

    plain_text = re.sub(r"<[^>]+>"," ",storage_html)
    plain_text = re.sub(r"\s+"," ",html.unescape(plain_text)).strip()
    webui = data.get("_links",{}).get("webui","")

    page_url = (
        f"{url}/wiki{webui}"
        if webui.startswith("/")
        else f"{url}/wiki/{webui}"
    )

    result = {
        "id": data.get("id"),
        "title": data.get("title"),
        "space_key": data.get("space",{}).get("key"),
        "version":data.get("version",{}).get("number"),
        "url":page_url,
        "content":plain_text
    }

    if include_html:
        result["html"] = storage_html

    return result