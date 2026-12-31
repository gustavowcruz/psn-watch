"""Testes unitários para a camada de banco SQLite (src/database)."""

from __future__ import annotations

import unittest

from src.database import (
    JogoJaExisteError,
    buscar_historico_precos,
    buscar_jogo_por_psn_id,
    criar_jogo,
    desativar_jogo,
    get_connection,
    init_db,
    listar_jogos,
    resolve_sqlite_path,
    upsert_jogo,
)


class DatabaseRepositoryTests(unittest.TestCase):
    """Testa schema, deduplicação, filtros, soft delete e histórico de preços."""

    def setUp(self) -> None:
        self.conn = get_connection(":memory:")
        init_db(conn=self.conn)

    def tearDown(self) -> None:
        self.conn.close()

    def test_resolve_sqlite_path(self) -> None:
        self.assertEqual(resolve_sqlite_path(":memory:"), ":memory:")
        self.assertEqual(resolve_sqlite_path("sqlite:///:memory:"), ":memory:")
        with self.assertRaises(ValueError):
            resolve_sqlite_path("postgresql://user:pass@localhost/db")

    def test_init_db_cria_tabelas_esperadas(self) -> None:
        rows = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
        tabelas = {row["name"] for row in rows}
        self.assertTrue(
            {"jogos", "historico_precos", "notificacoes_enviadas"}.issubset(tabelas)
        )

    def test_criar_jogo_e_impedir_duplicidade(self) -> None:
        jogo = criar_jogo(
            self.conn,
            psn_id="UP9000-CUSA07408_00-00000000GODOFWAR",
            titulo="God of War",
            url="https://store.playstation.com/pt-br/product/UP9000-CUSA07408_00-00000000GODOFWAR",
            plataforma="PS4/PS5",
            preco_atual=99.5,
            preco_alvo=79.9,
            preco_original=199.0,
            desconto_percentual=50,
        )

        self.assertEqual(jogo["psn_id"], "UP9000-CUSA07408_00-00000000GODOFWAR")
        self.assertTrue(jogo["ativo"])

        historico = buscar_historico_precos(self.conn, jogo["psn_id"])
        assert historico is not None
        self.assertEqual(historico["total_registros"], 1)
        self.assertEqual(historico["menor_preco_historico"], 99.5)

        with self.assertRaises(JogoJaExisteError):
            criar_jogo(
                self.conn,
                psn_id="UP9000-CUSA07408_00-00000000GODOFWAR",
                titulo="God of War Duplicado",
                url="https://store.playstation.com/pt-br/product/UP9000-CUSA07408_00-00000000GODOFWAR",
            )

    def test_upsert_preserva_preco_alvo_e_deduplica_historico(self) -> None:
        psn_id = "UP9000-PPSA01341_00-RETURNALSIE00000"
        url = f"https://store.playstation.com/pt-br/product/{psn_id}"

        upsert_jogo(
            self.conn,
            psn_id=psn_id,
            titulo="Returnal",
            url=url,
            preco_atual=299.9,
            preco_alvo=150.0,
            preco_original=349.9,
            desconto_percentual=14,
        )
        # Mesmos valores: não deve duplicar entrada no histórico
        upsert_jogo(
            self.conn,
            psn_id=psn_id,
            titulo="Returnal",
            url=url,
            preco_atual=299.9,
            preco_original=349.9,
            desconto_percentual=14,
        )
        # Queda real de preço: deve gerar novo registro e preservar preco_alvo
        atualizado = upsert_jogo(
            self.conn,
            psn_id=psn_id,
            titulo="Returnal",
            url=url,
            preco_atual=149.95,
            preco_original=349.9,
            desconto_percentual=57,
        )

        self.assertEqual(atualizado["preco_alvo"], 150.0)
        self.assertEqual(atualizado["preco_atual"], 149.95)

        historico = buscar_historico_precos(self.conn, psn_id)
        assert historico is not None
        self.assertEqual(historico["total_registros"], 2)
        self.assertEqual(historico["menor_preco_historico"], 149.95)

    def test_listar_jogos_com_filtros_e_soft_delete(self) -> None:
        criar_jogo(
            self.conn,
            psn_id="ID-GOW",
            titulo="God of War",
            url="https://store.playstation.com/pt-br/product/ID-GOW",
            preco_atual=99.5,
            preco_original=199.0,
            desconto_percentual=50,
        )
        criar_jogo(
            self.conn,
            psn_id="ID-SPIDER",
            titulo="Marvel's Spider-Man 2",
            url="https://store.playstation.com/pt-br/product/ID-SPIDER",
            preco_atual=249.9,
            preco_original=349.9,
            desconto_percentual=29,
        )

        por_nome = listar_jogos(self.conn, nome="god")
        self.assertEqual([j["psn_id"] for j in por_nome], ["ID-GOW"])

        por_preco = listar_jogos(self.conn, preco_max=150.0)
        self.assertEqual([j["psn_id"] for j in por_preco], ["ID-GOW"])

        por_desconto = listar_jogos(self.conn, desconto_min=40)
        self.assertEqual([j["psn_id"] for j in por_desconto], ["ID-GOW"])

        desativado = desativar_jogo(self.conn, "ID-GOW")
        assert desativado is not None
        self.assertFalse(desativado["ativo"])

        ativos = listar_jogos(self.conn, ativo=True)
        self.assertEqual([j["psn_id"] for j in ativos], ["ID-SPIDER"])

        todos = listar_jogos(self.conn, ativo=None)
        self.assertEqual(len(todos), 2)

        self.assertIsNone(desativar_jogo(self.conn, "ID-INEXISTENTE"))
        self.assertIsNone(buscar_jogo_por_psn_id(self.conn, "ID-INEXISTENTE"))


if __name__ == "__main__":
    unittest.main()
