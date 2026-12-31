"""Testes unitários e de integração para o módulo src/scraper (PS Store + Discord)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import httpx

from src.database import (
    buscar_historico_precos,
    buscar_jogo_por_psn_id,
    criar_jogo,
    get_connection,
    get_db,
    init_db,
    listar_notificacoes,
)
from src.scraper import (
    DiscordNotifier,
    PSStoreClient,
    PSStoreClientError,
    PSStoreParseError,
    ScraperSettings,
    ScraperWorker,
    avaliar_alerta,
    build_discord_payload,
    build_product_url,
    extract_psn_id_from_url,
    formatar_brl,
    parse_deals_page,
    parse_discount_percent,
    parse_price,
    parse_product_page,
)


def _html_next_data_product(
    *,
    psn_id: str,
    titulo: str,
    preco_atual: str,
    preco_original: str,
    desconto: str,
    plataformas: list[str] | None = None,
    imagem: str = "https://image.api.playstation.com/cover.jpg",
) -> str:
    next_data = {
        "props": {
            "pageProps": {
                "apolloState": {
                    f"Product:{psn_id}": {
                        "id": psn_id,
                        "name": titulo,
                        "platforms": plataformas or ["PS4", "PS5"],
                        "media": [
                            {"type": "IMAGE", "role": "SCREENSHOT", "url": "https://img/ss.jpg"},
                            {"type": "IMAGE", "role": "MASTER", "url": imagem},
                        ],
                        "price": {
                            "discountedPrice": preco_atual,
                            "basePrice": preco_original,
                            "discountText": desconto,
                            "isFree": False,
                        },
                    }
                }
            }
        }
    }
    return (
        "<html><head>"
        f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(next_data)}</script>'
        "</head><body></body></html>"
    )


class ScraperParserTests(unittest.TestCase):
    """Testa normalização de preços, descontos e parsing de HTML da PS Store."""

    def test_parse_price_e_discount_e_url(self) -> None:
        self.assertEqual(parse_price("R$ 99,50"), 99.5)
        self.assertEqual(parse_price("R$ 1.299,90"), 1299.9)
        self.assertEqual(parse_price("$59.99"), 59.99)
        self.assertEqual(parse_price("Gratuito"), 0.0)
        self.assertEqual(parse_price("Free"), 0.0)
        self.assertIsNone(parse_price(""))

        self.assertEqual(parse_discount_percent("-50%"), 50)
        self.assertEqual(parse_discount_percent("Economize 35%"), 35)
        self.assertEqual(
            parse_discount_percent(None, preco_atual=74.9, preco_original=199.0),
            62,
        )
        self.assertEqual(
            parse_discount_percent(0, preco_atual=99.5, preco_original=199.0),
            50,
        )

        url = "https://store.playstation.com/pt-br/product/UP9000-CUSA07408_00-00000000GODOFWAR"
        self.assertEqual(
            extract_psn_id_from_url(url),
            "UP9000-CUSA07408_00-00000000GODOFWAR",
        )
        self.assertEqual(
            build_product_url("UP9000-CUSA07408_00-00000000GODOFWAR"),
            url,
        )

    def test_parse_product_page_via_next_data(self) -> None:
        psn_id = "UP9000-CUSA07408_00-00000000GODOFWAR"
        url = build_product_url(psn_id)
        html = _html_next_data_product(
            psn_id=psn_id,
            titulo="God of War",
            preco_atual="R$ 99,50",
            preco_original="R$ 199,00",
            desconto="-50%",
        )

        game = parse_product_page(html, url)
        self.assertEqual(game.psn_id, psn_id)
        self.assertEqual(game.titulo, "God of War")
        self.assertEqual(game.preco_atual, 99.5)
        self.assertEqual(game.preco_original, 199.0)
        self.assertEqual(game.desconto_percentual, 50)
        self.assertEqual(game.plataforma, "PS4/PS5")
        self.assertEqual(game.imagem_url, "https://image.api.playstation.com/cover.jpg")

    def test_parse_product_page_fallback_dom_e_json_ld(self) -> None:
        psn_id = "UP0001-PPSA01234_00-TESTGAME00000000"
        url = build_product_url(psn_id)
        html = """
        <html>
          <head>
            <meta property="og:image" content="https://img.example.com/capa.jpg" />
            <script type="application/ld+json">
              {"@type": "VideoGame", "name": "Hollow Knight", "sku": "UP0001-PPSA01234_00-TESTGAME00000000", "offers": {"price": "31.25"}}
            </script>
          </head>
          <body>
            <span data-qa="mfeCtaMain#offer0#finalPrice">R$ 31,25</span>
            <span data-qa="mfeCtaMain#offer0#originalPrice">R$ 62,50</span>
            <span data-qa="mfeCtaMain#offer0#discountInfo">Economize 50%</span>
            <dd data-qa="gameInfo#releaseInformation#platform-value">PS4</dd>
          </body>
        </html>
        """
        game = parse_product_page(html, url)
        self.assertEqual(game.titulo, "Hollow Knight")
        self.assertEqual(game.preco_atual, 31.25)
        self.assertEqual(game.preco_original, 62.5)
        self.assertEqual(game.desconto_percentual, 50)
        self.assertEqual(game.plataforma, "PS4")
        self.assertEqual(game.imagem_url, "https://img.example.com/capa.jpg")

        with self.assertRaises(PSStoreParseError):
            parse_product_page("<html><body>Vazio</body></html>", "https://store.playstation.com/pt-br/pages/deals")

    def test_dom_preco_prevalece_sobre_json_ld_desatualizado(self) -> None:
        psn_id = "UP9000-CUSA07408_00-00000000GODOFWAR"
        url = build_product_url(psn_id)
        html = """
        <html>
          <head>
            <script type="application/ld+json">
              {"@type": "VideoGame", "name": "God of War", "sku": "UP9000-CUSA07408_00-00000000GODOFWAR", "image": "https://img.example.com/gow.png", "offers": {"price": "104.5"}}
            </script>
          </head>
          <body>
            <span data-qa="mfeCtaMain#offer0#finalPrice">R$ 114,90</span>
            <span data-qa="mfeCtaMain#offer0#originalPrice">R$ 114,90</span>
            <dd data-qa="gameInfo#releaseInformation#platform-value">PS4</dd>
          </body>
        </html>
        """
        game = parse_product_page(html, url)
        self.assertEqual(game.preco_atual, 114.9)
        self.assertEqual(game.preco_original, 114.9)
        self.assertEqual(game.desconto_percentual, 0)
        self.assertEqual(game.imagem_url, "https://img.example.com/gow.png")

    def test_parse_deals_page_next_data_e_dom(self) -> None:
        html_next = _html_next_data_product(
            psn_id="ID-DEAL-1",
            titulo="Returnal",
            preco_atual="R$ 149,95",
            preco_original="R$ 349,90",
            desconto="-57%",
            plataformas=["PS5"],
        )
        jogos = parse_deals_page(html_next)
        self.assertEqual(len(jogos), 1)
        self.assertEqual(jogos[0].psn_id, "ID-DEAL-1")
        self.assertEqual(jogos[0].desconto_percentual, 57)

        html_dom = """
        <html><body>
          <a href="/pt-br/product/ID-DEAL-2">
            <img src="https://img.example.com/2.jpg" />
            <span data-qa="ems-sdk-product-tile#product-name">Bloodborne</span>
            <span data-qa="ems-sdk-product-tile#price#display-price">R$ 49,75</span>
            <span data-qa="ems-sdk-product-tile#price#price-strikethrough">R$ 99,50</span>
            <span data-qa="ems-sdk-product-tile#discount-badge">-50%</span>
          </a>
        </body></html>
        """
        jogos_dom = parse_deals_page(html_dom)
        self.assertEqual(len(jogos_dom), 1)
        self.assertEqual(jogos_dom[0].titulo, "Bloodborne")
        self.assertEqual(jogos_dom[0].preco_atual, 49.75)
        self.assertEqual(jogos_dom[0].desconto_percentual, 50)


class ScraperClientTests(unittest.TestCase):
    """Testa tolerância a falhas e retries do PSStoreClient."""

    def test_retry_apos_503_e_timeout(self) -> None:
        psn_id = "UP9000-CUSA07408_00-00000000GODOFWAR"
        url = build_product_url(psn_id)
        html_ok = _html_next_data_product(
            psn_id=psn_id,
            titulo="God of War",
            preco_atual="R$ 79,90",
            preco_original="R$ 199,00",
            desconto="-60%",
        )
        tentativas = {"count": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            tentativas["count"] += 1
            if tentativas["count"] == 1:
                raise httpx.ReadTimeout("timeout simulado", request=request)
            if tentativas["count"] == 2:
                return httpx.Response(503, text="Service Unavailable")
            return httpx.Response(200, text=html_ok)

        with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
            client = PSStoreClient(
                max_retries=3,
                backoff_base=0.0,
                http_client=http_client,
            )
            game = client.fetch_product(url)

        self.assertEqual(tentativas["count"], 3)
        self.assertEqual(game.preco_atual, 79.9)

    def test_erro_404_nao_faz_retry(self) -> None:
        tentativas = {"count": 0}

        def handler(_: httpx.Request) -> httpx.Response:
            tentativas["count"] += 1
            return httpx.Response(404, text="Not Found")

        with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
            client = PSStoreClient(max_retries=3, backoff_base=0.0, http_client=http_client)
            with self.assertRaises(PSStoreClientError):
                client.fetch_product(build_product_url("ID-404"))

        self.assertEqual(tentativas["count"], 1)


class DiscordNotifierAndWorkerTests(unittest.TestCase):
    """Testa critérios de alerta, Rich Embed, deduplicação e ciclo completo do worker."""

    def test_avaliar_alerta_e_rich_embed(self) -> None:
        self.assertEqual(formatar_brl(1299.9), "R$ 1.299,90")
        self.assertEqual(formatar_brl(0.0), "Gratuito")

        jogo = {
            "id": 1,
            "psn_id": "ID-GOW",
            "titulo": "God of War",
            "url": build_product_url("ID-GOW"),
            "imagem_url": "https://img.example.com/gow.jpg",
            "plataforma": "PS4/PS5",
            "preco_atual": 74.9,
            "preco_alvo": 80.0,
            "preco_original": 199.0,
            "desconto_percentual": 62,
        }
        av = avaliar_alerta(jogo, preco_anterior=99.5, alert_min_discount_percent=20)
        self.assertTrue(av.should_alert)
        self.assertEqual(av.motivo, "preco_alvo")

        payload = build_discord_payload(
            jogo,
            motivo="preco_alvo",
            menor_preco_historico=74.9,
            preco_anterior=99.5,
        )
        embed = payload["embeds"][0]
        self.assertIn("Preço Alvo Atingido", embed["title"])
        self.assertIn("Menor preço histórico", embed["description"])
        self.assertEqual(embed["thumbnail"]["url"], "https://img.example.com/gow.jpg")
        nomes_campos = [f["name"] for f in embed["fields"]]
        self.assertIn("Preço Atual", nomes_campos)
        self.assertIn("Desconto", nomes_campos)
        self.assertIn("Menor Preço Histórico", nomes_campos)

    def test_worker_ciclo_completo_antiduplicacao_e_isolamento_de_erro(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = Path(tmp_dir) / "worker_test.db"
            db_url = f"sqlite:///{db_path.as_posix()}"
            init_db(database_url=db_url)

            url_gow = build_product_url("ID-GOW")
            url_erro = build_product_url("ID-ERRO")
            url_inativo = build_product_url("ID-INATIVO")

            with get_db(db_url) as conn:
                criar_jogo(
                    conn,
                    psn_id="ID-GOW",
                    titulo="God of War",
                    url=url_gow,
                    preco_atual=199.0,
                    preco_alvo=100.0,
                    preco_original=199.0,
                    desconto_percentual=0,
                )
                criar_jogo(
                    conn,
                    psn_id="ID-ERRO",
                    titulo="Jogo Instavel",
                    url=url_erro,
                    preco_atual=250.0,
                )
                criar_jogo(
                    conn,
                    psn_id="ID-INATIVO",
                    titulo="Jogo Desativado",
                    url=url_inativo,
                    preco_atual=100.0,
                    ativo=False,
                )

            preco_gow_atual = {"valor": "R$ 99,50", "desconto": "-50%"}
            webhooks_enviados: list[dict] = []

            def psn_handler(request: httpx.Request) -> httpx.Response:
                if "ID-ERRO" in str(request.url):
                    return httpx.Response(503, text="Temporarily Unavailable")
                if "ID-GOW" in str(request.url):
                    return httpx.Response(
                        200,
                        text=_html_next_data_product(
                            psn_id="ID-GOW",
                            titulo="God of War",
                            preco_atual=preco_gow_atual["valor"],
                            preco_original="R$ 199,00",
                            desconto=preco_gow_atual["desconto"],
                        ),
                    )
                return httpx.Response(404, text="Not Found")

            def discord_handler(request: httpx.Request) -> httpx.Response:
                webhooks_enviados.append(json.loads(request.content.decode("utf-8")))
                return httpx.Response(204)

            settings = ScraperSettings(
                database_url=db_url,
                discord_webhook_url="https://discord.com/api/webhooks/123456/token_valido",
                alert_min_discount_percent=20,
                scraper_max_retries=2,
            )

            with (
                httpx.Client(transport=httpx.MockTransport(psn_handler)) as psn_http,
                httpx.Client(transport=httpx.MockTransport(discord_handler)) as discord_http,
            ):
                client = PSStoreClient(max_retries=2, backoff_base=0.0, http_client=psn_http)
                notifier = DiscordNotifier(
                    webhook_url=settings.discord_webhook_url,
                    max_retries=2,
                    backoff_base=0.0,
                    http_client=discord_http,
                )
                worker = ScraperWorker(settings=settings, client=client, notifier=notifier)

                # 1º ciclo: ID-GOW cai para 99.50 (envia alerta); ID-ERRO falha sem quebrar o ciclo; ID-INATIVO é ignorado
                res1 = worker.run_cycle()
                self.assertEqual(res1.processados, 2)
                self.assertEqual(res1.atualizados, 1)
                self.assertEqual(res1.erros, 1)
                self.assertEqual(res1.alertas_enviados, 1)
                self.assertEqual(len(webhooks_enviados), 1)

                # 2º ciclo com o mesmo preço: não deve duplicar histórico nem reenviar alerta ao Discord
                res2 = worker.run_cycle()
                self.assertEqual(res2.alertas_enviados, 0)
                self.assertEqual(res2.alertas_ignorados, 1)
                self.assertEqual(len(webhooks_enviados), 1)

                # 3º ciclo com nova queda para R$ 74,90: deve registrar histórico e disparar novo alerta
                preco_gow_atual["valor"] = "R$ 74,90"
                preco_gow_atual["desconto"] = "-62%"
                res3 = worker.run_cycle()
                self.assertEqual(res3.alertas_enviados, 1)
                self.assertEqual(len(webhooks_enviados), 2)

            conn = get_connection(db_url)
            try:
                gow = buscar_jogo_por_psn_id(conn, "ID-GOW")
                assert gow is not None
                self.assertEqual(gow["preco_atual"], 74.9)
                self.assertEqual(gow["preco_alvo"], 100.0)

                hist = buscar_historico_precos(conn, "ID-GOW")
                assert hist is not None
                self.assertEqual(hist["total_registros"], 3)  # 199.0 -> 99.5 -> 74.9
                self.assertEqual(hist["menor_preco_historico"], 74.9)

                notifs = listar_notificacoes(conn, int(gow["id"]))
                self.assertEqual(len(notifs), 2)
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main()
