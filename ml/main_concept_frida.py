# pip install qdrant-client numpy
import os
import sys
import math
import pickle
import numpy as np
from typing import List, Dict, Any, Tuple
from qdrant_client import QdrantClient, models
import httpx

import torch
import torch.nn.functional as F
from transformers import AutoTokenizer, T5EncoderModel


def pool(hidden_state, mask, pooling_method="cls"):
    if pooling_method == "mean":
        s = torch.sum(hidden_state * mask.unsqueeze(-1).float(), dim=1)
        d = mask.sum(axis=1, keepdim=True).float()
        return s / d
    elif pooling_method == "cls":
        return hidden_state[:, 0]

device = "cuda"
    
tokenizer = AutoTokenizer.from_pretrained("ai-forever/FRIDA")
model = T5EncoderModel.from_pretrained("ai-forever/FRIDA").to(device)
kmeans_clf = pickle.load(open("kmeans_on_frida_embeds.pickle", "rb"))
cluster_names_dict = pickle.load(open("kmeans_cluster_names.pickle", "rb"))

# ---- конфиг ----
QDRANT_URL    = "http://qdrant.qdrant.svc.cluster.local"
COLL          = "collection_frida_new_dataset"
SPARSE_NAME   = "sparse_vector"
DENSE_NAME    = "dense_vector"
TFIDF_PATH    = "tfidf_new.pickle"
TOP_K_DEFAULT = 50

qdrant = QdrantClient(url=QDRANT_URL)

def get_embedings(texts: List[str]):
    inputs = [
        f"search_query: {text}" for text in texts
    ]

    tokenized_inputs = tokenizer(inputs, max_length=512, padding=True, truncation=True, return_tensors="pt").to(device)
    
    with torch.no_grad():
        outputs = model(**tokenized_inputs)
        
    embeddings = pool(
        outputs.last_hidden_state, 
        tokenized_inputs["attention_mask"],
        pooling_method="cls" # or try "mean"
    )
    all_embeddings = embeddings.cpu().detach().numpy()
    return [all_embeddings[i, :] for i in range(len(texts))]
    


def _dense_embed(text: str) -> List[float]:
    return get_embedings([text])[0]


def vector_search(query_text: str, limit: int) -> List[Dict[str, Any]]:
    dvec = _dense_embed(query_text)
    cluster = cluster_names_dict[kmeans_clf.predict(dvec.reshape(1, -1))[0]]
    
    resp = qdrant.query_points(
        collection_name=COLL,
        query=dvec,
        with_payload=True,
        limit=limit,
    )
    return {
        "data":
            [
                {
                    "id": p.id,
                    "score": p.score,
                    "text": (p.payload or {}).get("text"),
                    "page": (p.payload or {}).get("page"),
                    "filename": (p.payload or {}).get("filename"),
                    "link": (p.payload or {}).get("link"),
                    "file": (p.payload or {}).get("filename"),
                } for p in resp.points
            ],
        "cluster": cluster
    }

def print_results(items: List[Dict[str, Any]]):
    if not items:
        print("ничего не найдено.")
        return
    for i, r in enumerate(items, 1):
        where = f"{r.get('filename') or ''}:{r.get('page')}" if r.get('filename') or r.get('page') else ""
        snippet = (r.get("text") or "").replace("\n", " ")

        print(f"{i:2d}. score={r['score']:.4f} {where}\n    {snippet}\n")

def create_prompt_by_question_and_context(question: str, context: List[str], is_short=True, limit: int = 3) -> str:
    prompt = f"""Ты модель для ответов на вопросы и консультирования пользователей по статье 223-ФЗ Российского законодательства.
    Иногда тебе даётся контекст для ответа или пользователи просят сгенерировать более короткий или развёрнутый ответ.
    Прислушивайся к его ответам и опирайся только на реальные факты. ВОПРОС: {question} КОНТЕКСТ:"""
    prompt = f"""Контекст, который может быть полезен для ответа: """
    prompt += "\n".join(context)

    return prompt

def get_prompt_for_answer_question(question: str, limit: int = 4, is_short: bool = True) -> str:
    results = vector_search(question, limit=limit)
    results, cluster = results["data"], results["cluster"]
    context = [i["text"] for i in results]
    prompt = create_prompt_by_question_and_context(question, context, is_short, limit)
    print("PROMPT!!!!", prompt)

    links = [i["link"] for i in results if i["link"] is not None]
    files = [i["file"] for i in results if i["file"] is not None]
    pages = [i["page"] for i in results if i["page"] is not None]

    return {"prompt": prompt, "cluster": cluster, "links": links, "files": files, "pages": pages}


# get_prompt_for_answer_question("что такое таран??", is_short=False)

