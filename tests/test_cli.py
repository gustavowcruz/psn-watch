"""Testes unitários, arquiteturais (RNF-02) e de integração da CLI (src/cli)."""

from __future__ import annotations

import ast
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from src.api.config import get_settings
from src.api.main import create_app
from src.cli import (
    APIConflictError,
    APIConnectionError,
    APINotFoundError,
    APIResponseError,
    PSNApiClient,
)
from src.cli.main import app as cli_app
from src.database import get_db, upsert_jogo


class ArchitectureDecouplingTests(unittest.TestCase):
    """Garante RNF-02 e ADR 0003: zero imports de src/database ou sqlite3 em src/cli."""

    def test_cli_nao_importa_database_nem_sqlite(self) -> None:
        cli_dir = Path(__file__).resolve().parent.parent / "src" / "cli"
        arquivos = list(cli_dir.rglob("*.py"))
        self.assertGreater(len(arquivos), 0)

        for arquivo in arquivos:
            tree = ast.parse(arquivo.read_text(encoding="utf-8"), filename=str(arquivo))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertFalse(
                            alias.name.startswith("src.database") or alias.name == "sqlite3",
                            f"Import proibido '{alias.name}' encontrado em {arquivo}",
                        )
                elif isinstance(node, ast.ImportFrom):
                    modulo = node.module or ""
                    self.assertFalse(
                        modulo.startswith("src.database") or modulo == "sqlite3",
                        f"Import proibido 'from {modulo}' encontrado em {arquivo}",
                    )


class PSNApiClientTests(unittest.TestCase):
    """Testa o cliente HTTP da CLI com transporte simulado."""

    def test_parametros_de_busca_e_erros_http(self) -> None:
        capturado: dict[str, str] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/jogos":
                capturado["query"] = str(request.url.query.decode("utf-8"))
                return httpx.Response(200, json=[])
            if request.url.path == "/jogos/404":
                return httpx.Response(404, json={"detail": "Não encontrado"})
            if request.url.path == "/jogos/409":
                return httpx.Response(409, json={"detail": "Já existe"})
            if request.url.path == "/jogos/500":
                return httpx.Response(500, json={"detail": "Erro interno"})
            return httpx.Response(200, json={"status": "ok"})

        with httpx.Client(
            base_url="http://api.test",
            transport=httpx.MockTransport(handler),
        ) as http_client:
            client = PSNApiClient(base_url="http://api.test", http_client=http_client)
            self.assertEqual(
                client.listar_jogos(
                    nome="God of War",
                    max_price=150.0,
                    min_discount=30,
                    incluir_inativos=True,
                ),
                [],
            )
            self.assertIn("nome=God+of+War", capturado["query"])
            self.assertIn("max_price=150.0", capturado["query"])
            self.assertIn("min_discount=30", capturado["query"])
            self.assertIn("incluir_inativos=true", capturado["query"])

            with self.assertRaises(APINotFoundError):
                client.obter_jogo("404")
            with self.assertRaises(APIConflictError):
                client.obter_jogo("409")
            with self.assertRaises(APIResponseError):
                client.obter_jogo("500")

    def test_erro_conexao_e_timeout(self) -> None:
        def fail_connect(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("Connection refused", request=request)

        with httpx.Client(
            base_url="http://offline.test",
            transport=httpx.MockTransport(fail_connect),
        ) as http_client:
            client = PSNApiClient(base_url="http://offline.test", http_client=http_client)
            with self.assertRaises(APIConnectionError):
                client.health()

        def fail_timeout(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("Timed out", request=request)

        with httpx.Client(
            base_url="http://slow.test",
            transport=httpx.MockTransport(fail_timeout),
        ) as http_client:
            client = PSNApiClient(base_url="http://slow.test", http_client=http_client)
            with self.assertRaises(APIConnectionError):
                client.health()


class CLIEndToEndTests(unittest.TestCase):
    """Testa todos os comandos da CLI Typer + Rich contra a API FastAPI real em banco isolado."""

    def setUp(self) -> None:
        self._temp_dir = tempfile.TemporaryDirectory()
        self._db_path = Path(self._temp_dir.name) / "cli_e2e.db"
        self._database_url = f"sqlite:///{self._db_path.as_posix()}"
        self._previous_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = self._database_url
        get_settings.cache_clear()

        self._api_app = create_app()
        self._test_client_cm = TestClient(self._api_app)
        self._test_client = self._test_client_cm.__enter__()
        self.runner = CliRunner()

    def tearDown(self) -> None:
        self._test_client_cm.__exit__(None, None, None)
        if self._previous_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = self._previous_db_url
        get_settings.cache_clear()
        self._temp_dir.cleanup()

    def _mock_build_client(self, api_url: str | None = None) -> PSNApiClient:
        # Usa o TestClient (subclasse de httpx.Client) sem fechá-lo ao encerrar cada comando
        return PSNApiClient(
            base_url=api_url or "http://testserver",
            http_client=self._test_client,
        )

    def test_fluxo_completo_cli_com_filtros_e_historico(self) -> None:
        with patch("src.cli.main.build_api_client", side_effect=self._mock_build_client):
            # 1. Status da API
            res_status = self.runner.invoke(cli_app, ["status"])
            self.assertEqual(res_status.exit_code, 0, res_status.output)
            self.assertIn("connected", res_status.output)

            # 2. Cadastra dois jogos pela CLI
            res_add1 = self.runner.invoke(
                cli_app,
                [
                    "adicionar",
                    "--psn-id",
                    "ID-GOW",
                    "--titulo",
                    "God of War",
                    "--url",
                    "https://store.playstation.com/pt-br/product/ID-GOW",
                    "--plataforma",
                    "PS4/PS5",
                    "--preco-atual",
                    "99.5",
                    "--preco-alvo",
                    "80.0",
                    "--preco-original",
                    "199.0",
                    "--desconto",
                    "50",
                ],
            )
            self.assertEqual(res_add1.exit_code, 0, res_add1.output)
            self.assertIn("God of War", res_add1.output)

            # Duplicado retorna código 1 com mensagem amigável
            res_dup = self.runner.invoke(
                cli_app,
                [
                    "adicionar",
                    "--psn-id",
                    "ID-GOW",
                    "--titulo",
                    "God of War",
                    "--url",
                    "https://store.playstation.com/pt-br/product/ID-GOW",
                ],
            )
            self.assertEqual(res_dup.exit_code, 1)

            res_add2 = self.runner.invoke(
                cli_app,
                [
                    "adicionar",
                    "--psn-id",
                    "ID-SPIDER",
                    "--titulo",
                    "Marvel's Spider-Man 2",
                    "--url",
                    "https://store.playstation.com/pt-br/product/ID-SPIDER",
                    "--plataforma",
                    "PS5",
                    "--preco-atual",
                    "249.9",
                    "--preco-original",
                    "349.9",
                    "--desconto",
                    "29",
                ],
            )
            self.assertEqual(res_add2.exit_code, 0, res_add2.output)

            # 3. Buscar por nome, --max-price e --min-discount (RF-08, RF-09, RF-10)
            res_busca = self.runner.invoke(
                cli_app,
                ["buscar", "god", "--max-price", "120", "--min-discount", "40"],
            )
            self.assertEqual(res_busca.exit_code, 0, res_busca.output)
            self.assertIn("God of War", res_busca.output)
            self.assertIn("R$ 99,50", res_busca.output)
            self.assertIn("-50%", res_busca.output)
            self.assertNotIn("Spider-Man", res_busca.output)

            # 4. Detalhe de um jogo
            res_det = self.runner.invoke(cli_app, ["detalhe", "ID-GOW"])
            self.assertEqual(res_det.exit_code, 0, res_det.output)
            self.assertIn("PS4/PS5", res_det.output)

            # 5. Simula queda de preço no histórico e consulta `historico` (RF-11)
            with get_db(self._database_url) as conn:
                upsert_jogo(
                    conn,
                    psn_id="ID-GOW",
                    titulo="God of War",
                    url="https://store.playstation.com/pt-br/product/ID-GOW",
                    preco_atual=74.9,
                    preco_original=199.0,
                    desconto_percentual=62,
                )

            res_hist = self.runner.invoke(cli_app, ["historico", "ID-GOW"])
            self.assertEqual(res_hist.exit_code, 0, res_hist.output)
            self.assertIn("R$ 74,90", res_hist.output)
            self.assertIn("Menor Preço Histórico", res_hist.output)
            self.assertIn("-62%", res_hist.output)

            # 6. Soft delete via `remover` e listagem com `--incluir-inativos`
            res_rem = self.runner.invoke(cli_app, ["remover", "ID-GOW"])
            self.assertEqual(res_rem.exit_code, 0, res_rem.output)

            res_ativos = self.runner.invoke(cli_app, ["buscar"])
            self.assertEqual(res_ativos.exit_code, 0, res_ativos.output)
            self.assertNotIn("God of War", res_ativos.output)
            self.assertIn("Spider-Man", res_ativos.output)

            res_todos = self.runner.invoke(cli_app, ["buscar", "--incluir-inativos"])
            self.assertEqual(res_todos.exit_code, 0, res_todos.output)
            self.assertIn("God of War", res_todos.output)
            self.assertIn("Inativo", res_todos.output)

            # 7. Jogo inexistente retorna código 1
            res_404 = self.runner.invoke(cli_app, ["historico", "ID-NAO-EXISTE"])
            self.assertEqual(res_404.exit_code, 1)

    def test_cli_trata_api_offline_sem_traceback(self) -> None:
        def offline_factory(_: str | None = None) -> PSNApiClient:
            def fail(request: httpx.Request) -> httpx.Response:
                raise httpx.ConnectError("Connection refused", request=request)

            return PSNApiClient(
                base_url="http://127.0.0.1:8000",
                http_client=httpx.Client(
                    base_url="http://127.0.0.1:8000",
                    transport=httpx.MockTransport(fail),
                ),
            )

        with patch("src.cli.main.build_api_client", side_effect=offline_factory):
            res = self.runner.invoke(cli_app, ["buscar"])
            self.assertEqual(res.exit_code, 1)
            self.assertIn("Erro de conexão", res.output)


if __name__ == "__main__":
    unittest.main()
