"""Testes de integração da API FastAPI (src/api)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from src.api.config import get_settings
from src.api.main import create_app
from src.database import get_db, upsert_jogo


class ApiEndpointsTests(unittest.TestCase):
    """Testa health check, CRUD de jogos, histórico, filtros e documentação OpenAPI."""

    def setUp(self) -> None:
        self._temp_dir = tempfile.TemporaryDirectory()
        self._db_path = Path(self._temp_dir.name) / "test_psn_monitor.db"
        self._database_url = f"sqlite:///{self._db_path.as_posix()}"
        self._previous_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = self._database_url
        get_settings.cache_clear()

        self._app = create_app()
        self._client_cm = TestClient(self._app)
        self.client = self._client_cm.__enter__()

    def tearDown(self) -> None:
        self._client_cm.__exit__(None, None, None)
        if self._previous_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = self._previous_db_url
        get_settings.cache_clear()
        self._temp_dir.cleanup()

    def _payload_gow(self) -> dict:
        return {
            "psn_id": "UP9000-CUSA07408_00-00000000GODOFWAR",
            "titulo": "God of War",
            "url": "https://store.playstation.com/pt-br/product/UP9000-CUSA07408_00-00000000GODOFWAR",
            "plataforma": "PS4/PS5",
            "preco_atual": 99.5,
            "preco_alvo": 79.9,
            "preco_original": 199.0,
            "desconto_percentual": 50,
        }

    def test_health_e_documentacao_openapi(self) -> None:
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        body = health.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["database"], "connected")

        docs = self.client.get("/docs")
        self.assertEqual(docs.status_code, 200)

        openapi = self.client.get("/openapi.json")
        self.assertEqual(openapi.status_code, 200)
        tag_names = {tag["name"] for tag in openapi.json().get("tags", [])}
        self.assertEqual(tag_names, {"Sistema", "Jogos", "Histórico de Preços"})

    def test_criar_listar_filtrar_e_conflito(self) -> None:
        payload_gow = self._payload_gow()
        criado = self.client.post("/jogos", json=payload_gow)
        self.assertEqual(criado.status_code, 201)
        self.assertEqual(criado.json()["psn_id"], payload_gow["psn_id"])

        duplicado = self.client.post("/jogos", json=payload_gow)
        self.assertEqual(duplicado.status_code, 409)

        segundo = self.client.post(
            "/jogos",
            json={
                "psn_id": "UP9000-PPSA03016_00-SPIDERMAN2000000",
                "titulo": "Marvel's Spider-Man 2",
                "url": "https://store.playstation.com/pt-br/product/UP9000-PPSA03016_00-SPIDERMAN2000000",
                "plataforma": "PS5",
                "preco_atual": 249.9,
                "preco_original": 349.9,
                "desconto_percentual": 29,
            },
        )
        self.assertEqual(segundo.status_code, 201)

        todos = self.client.get("/jogos")
        self.assertEqual(todos.status_code, 200)
        self.assertEqual(len(todos.json()), 2)

        filtrados = self.client.get(
            "/jogos",
            params={"nome": "god", "max_price": 120.0, "min_discount": 40},
        )
        self.assertEqual(filtrados.status_code, 200)
        self.assertEqual([j["titulo"] for j in filtrados.json()], ["God of War"])

    def test_buscar_detalhe_historico_e_soft_delete(self) -> None:
        payload_gow = self._payload_gow()
        psn_id = payload_gow["psn_id"]
        self.client.post("/jogos", json=payload_gow)

        detalhe = self.client.get(f"/jogos/{psn_id}")
        self.assertEqual(detalhe.status_code, 200)
        self.assertEqual(detalhe.json()["titulo"], "God of War")

        # Simula nova coleta com preço menor para validar menor_preco_historico
        with get_db(self._database_url) as conn:
            upsert_jogo(
                conn,
                psn_id=psn_id,
                titulo="God of War",
                url=payload_gow["url"],
                preco_atual=74.9,
                preco_original=199.0,
                desconto_percentual=62,
            )

        historico = self.client.get(f"/jogos/{psn_id}/historico")
        self.assertEqual(historico.status_code, 200)
        hist_body = historico.json()
        self.assertEqual(hist_body["total_registros"], 2)
        self.assertEqual(hist_body["menor_preco_historico"], 74.9)

        remocao = self.client.delete(f"/jogos/{psn_id}")
        self.assertEqual(remocao.status_code, 200)
        self.assertFalse(remocao.json()["ativo"])

        ativos = self.client.get("/jogos")
        self.assertEqual(ativos.json(), [])

        com_inativos = self.client.get("/jogos", params={"incluir_inativos": True})
        self.assertEqual(len(com_inativos.json()), 1)

        self.assertEqual(self.client.get("/jogos/INEXISTENTE").status_code, 404)
        self.assertEqual(self.client.get("/jogos/INEXISTENTE/historico").status_code, 404)
        self.assertEqual(self.client.delete("/jogos/INEXISTENTE").status_code, 404)


if __name__ == "__main__":
    unittest.main()
