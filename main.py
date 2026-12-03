from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
import sqlite3
import threading
from typing import Literal, Optional
import webbrowser
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import uvicorn

from db import get_db, init_db

BASE_DIR = Path(__file__).resolve().parent
PORTA = 5172

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(title="Safira Joias - Gestão Local", lifespan=lifespan)

app = FastAPI(title="Safira Joias - Gestão Local", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
# ==========================================
# SCHEMAS
# ==========================================

class TipoJoiaCreate(BaseModel):
    nome: str = Field(..., min_length=2, max_length=30)

class TipoProdutoCreate(BaseModel):
    nome: str = Field(..., min_length=2, max_length=50)

class ModeloCreate(BaseModel):
    nome: str = Field(..., min_length=2, max_length=50)
    fk_tipo_produto: int

class ProdutoCreate(BaseModel):
    sku: Optional[str] = None
    nome: str = Field(..., min_length=2, max_length=120)
    observacoes: Optional[str] = None
    material: str = Field(..., max_length=50)
    banho: Optional[str] = None
    garantia_meses: int = Field(0, ge=0)
    valor_custo: float = Field(..., ge=0)
    valor_venda: float = Field(..., ge=0)
    peso_gramas: float = Field(..., gt=0)
    medida_mm: Optional[float] = Field(None, gt=0)
    quantidade_estoque: int = Field(0, ge=0)
    caminho_imagem: Optional[str] = None
    fk_tipo_joia: int
    fk_tipo_produto: int
    fk_modelo: int

class AjusteEstoque(BaseModel):
    delta: int

class ServicoCreate(BaseModel):
    nome_cliente: str = Field(..., min_length=2, max_length=100)
    telefone_cliente: str = Field(..., pattern=r"^[0-9]{10,15}$")
    descricao_servico: str = Field(..., min_length=3)
    valor_servico: float = Field(..., ge=0)
    data_previsao: Optional[date] = None
    fk_produto: Optional[int] = None

class StatusServicoUpdate(BaseModel):
    status: Literal["ORCAMENTO", "EM_ANDAMENTO", "CONCLUIDO", "ENTREGUE", "CANCELADO"]

# ==========================================
# FRONTEND
# ==========================================

@app.get("/")
def abrir_painel():
    return FileResponse(BASE_DIR / "index.html")

# ==========================================
# AUXILIARES (Tipos, Categorias e Modelos)
# ==========================================

@app.get("/filtros")
def listar_filtros(db: sqlite3.Connection = Depends(get_db)):
    return {
        "tipos_joia": [dict(r) for r in db.execute("SELECT * FROM tipo_joia ORDER BY nome")],
        "tipos_produto": [dict(r) for r in db.execute("SELECT * FROM tipo_produto ORDER BY nome")],
        "modelos": [dict(r) for r in db.execute("SELECT * FROM modelo_produto ORDER BY nome")],
    }

@app.post("/tipos-joia", status_code=201)
def criar_tipo_joia(dados: TipoJoiaCreate, db: sqlite3.Connection = Depends(get_db)):
    try:
        cur = db.execute("INSERT INTO tipo_joia (nome) VALUES (?)", (dados.nome,))
        db.commit()
        return {"id_tipo_joia": cur.lastrowid, "nome": dados.nome}
    except sqlite3.IntegrityError:
        raise HTTPException(400, "Tipo de joia já cadastrado.")

@app.post("/tipos-produto", status_code=201)
def criar_tipo_produto(dados: TipoProdutoCreate, db: sqlite3.Connection = Depends(get_db)):
    try:
        cur = db.execute("INSERT INTO tipo_produto (nome) VALUES (?)", (dados.nome,))
        db.commit()
        return {"id_tipo_produto": cur.lastrowid, "nome": dados.nome}
    except sqlite3.IntegrityError:
        raise HTTPException(400, "Categoria já cadastrada.")

@app.post("/modelos", status_code=201)
def criar_modelo(dados: ModeloCreate, db: sqlite3.Connection = Depends(get_db)):
    try:
        cur = db.execute(
            "INSERT INTO modelo_produto (nome, fk_tipo_produto) VALUES (?, ?)",
            (dados.nome, dados.fk_tipo_produto),
        )
        db.commit()
        return {"id_modelo": cur.lastrowid, **dados.model_dump()}
    except sqlite3.IntegrityError:
        raise HTTPException(400, "Modelo já existe para esta categoria ou categoria inválida.")

# ==========================================
# ESTOQUE DE PRODUTOS
# ==========================================

@app.get("/produtos")
def listar_produtos(
    busca: Optional[str] = Query(None),
    tipo_produto: Optional[int] = Query(None),
    apenas_ativos: bool = True,
    db: sqlite3.Connection = Depends(get_db),
):
    query = """
        SELECT p.*,
               tj.nome AS classificacao,
               tp.nome AS categoria,
               mp.nome AS modelo
        FROM produto p
        JOIN tipo_joia tj ON p.fk_tipo_joia = tj.id_tipo_joia
        JOIN tipo_produto tp ON p.fk_tipo_produto = tp.id_tipo_produto
        JOIN modelo_produto mp ON p.fk_modelo = mp.id_modelo
        WHERE (? = 0 OR p.ativo = 1)
          AND (? IS NULL OR p.fk_tipo_produto = ?)
          AND (? IS NULL OR p.nome LIKE ? OR p.sku LIKE ?)
        ORDER BY p.nome ASC
    """
    termo = f"%{busca}%" if busca else None
    rows = db.execute(query, (int(apenas_ativos), tipo_produto, tipo_produto, busca, termo, termo)).fetchall()
    return [dict(r) for r in rows]

@app.post("/produtos", status_code=201)
def criar_produto(produto: ProdutoCreate, db: sqlite3.Connection = Depends(get_db)):
    query = """
        INSERT INTO produto (
            sku, nome, observacoes, material, banho, garantia_meses,
            valor_custo, valor_venda, peso_gramas, medida_mm,
            quantidade_estoque, caminho_imagem,
            fk_tipo_joia, fk_tipo_produto, fk_modelo
        ) VALUES (
            :sku, :nome, :observacoes, :material, :banho, :garantia_meses,
            :valor_custo, :valor_venda, :peso_gramas, :medida_mm,
            :quantidade_estoque, :caminho_imagem,
            :fk_tipo_joia, :fk_tipo_produto, :fk_modelo
        )
    """
    try:
        cur = db.execute(query, produto.model_dump())
        db.commit()
        row = db.execute("SELECT * FROM produto WHERE id_produto = ?", (cur.lastrowid,)).fetchone()
        return dict(row)
    except sqlite3.IntegrityError as e:
        raise HTTPException(400, f"Erro de integridade (SKU duplicado ou FK inválida): {e}")

@app.patch("/produtos/{id_produto}/estoque")
def ajustar_estoque(id_produto: int, ajuste: AjusteEstoque, db: sqlite3.Connection = Depends(get_db)):
    try:
        cur = db.execute(
            """
            UPDATE produto
            SET quantidade_estoque = quantidade_estoque + ?,
                atualizado_em = CURRENT_TIMESTAMP
            WHERE id_produto = ? AND ativo = 1
            """,
            (ajuste.delta, id_produto),
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "Produto não encontrado.")
        db.commit()
        row = db.execute("SELECT id_produto, nome, quantidade_estoque FROM produto WHERE id_produto = ?", (id_produto,)).fetchone()
        return dict(row)
    except sqlite3.IntegrityError:
        raise HTTPException(400, "Operação bloqueada: o estoque não pode ficar negativo.")

@app.delete("/produtos/{id_produto}")
def desativar_produto(id_produto: int, db: sqlite3.Connection = Depends(get_db)):
    cur = db.execute(
        "UPDATE produto SET ativo = 0, atualizado_em = CURRENT_TIMESTAMP WHERE id_produto = ?",
        (id_produto,),
    )
    if cur.rowcount == 0:
        raise HTTPException(404, "Produto não encontrado.")
    db.commit()
    return {"mensagem": "Produto arquivado com sucesso."}

# ==========================================
# CONTROLE DE SERVIÇOS
# ==========================================

@app.get("/servicos")
def listar_servicos(status: Optional[str] = None, db: sqlite3.Connection = Depends(get_db)):
    query = """
        SELECT s.*, p.nome AS nome_produto
        FROM servico s
        LEFT JOIN produto p ON s.fk_produto = p.id_produto
        WHERE (? IS NULL OR s.status = ?)
        ORDER BY s.data_entrada DESC
    """
    rows = db.execute(query, (status, status)).fetchall()
    return [dict(r) for r in rows]

@app.post("/servicos", status_code=201)
def criar_servico(servico: ServicoCreate, db: sqlite3.Connection = Depends(get_db)):
    dados = servico.model_dump()
    if dados["data_previsao"]:
        dados["data_previsao"] = dados["data_previsao"].isoformat()

    try:
        cur = db.execute(
            """
            INSERT INTO servico (
                nome_cliente, telefone_cliente, descricao_servico,
                valor_servico, data_previsao, fk_produto
            ) VALUES (
                :nome_cliente, :telefone_cliente, :descricao_servico,
                :valor_servico, :data_previsao, :fk_produto
            )
            """,
            dados,
        )
        db.commit()
        row = db.execute("SELECT * FROM servico WHERE id_servico = ?", (cur.lastrowid,)).fetchone()
        return dict(row)
    except sqlite3.IntegrityError:
        raise HTTPException(400, "Produto referenciado não existe.")

@app.patch("/servicos/{id_servico}/status")
def atualizar_status_servico(id_servico: int, dados: StatusServicoUpdate, db: sqlite3.Connection = Depends(get_db)):
    cur = db.execute(
        """
        UPDATE servico
        SET status = ?,
            data_conclusao = CASE WHEN ? IN ('CONCLUIDO', 'ENTREGUE') THEN CURRENT_TIMESTAMP ELSE data_conclusao END
        WHERE id_servico = ?
        """,
        (dados.status, dados.status, id_servico),
    )
    if cur.rowcount == 0:
        raise HTTPException(404, "Serviço não encontrado.")
    db.commit()
    row = db.execute("SELECT * FROM servico WHERE id_servico = ?", (id_servico,)).fetchone()
    return dict(row)

# ==========================================
# DASHBOARD
# ==========================================

@app.get("/dashboard/resumo")
def resumo_dashboard(db: sqlite3.Connection = Depends(get_db)):
    prod = db.execute("""
        SELECT
            COUNT(*) AS total_produtos_ativos,
            COALESCE(SUM(quantidade_estoque), 0) AS total_pecas_estoque,
            ROUND(COALESCE(SUM(valor_custo * quantidade_estoque), 0), 2) AS custo_total_estoque,
            ROUND(COALESCE(SUM(valor_venda * quantidade_estoque), 0), 2) AS valor_venda_estoque,
            SUM(CASE WHEN quantidade_estoque <= 2 THEN 1 ELSE 0 END) AS produtos_estoque_baixo
        FROM produto
        WHERE ativo = 1
    """).fetchone()

    serv = db.execute("""
        SELECT
            SUM(CASE WHEN status IN ('ORCAMENTO', 'EM_ANDAMENTO') THEN 1 ELSE 0 END) AS servicos_pendentes,
            ROUND(COALESCE(SUM(CASE
                WHEN status IN ('CONCLUIDO', 'ENTREGUE')
                 AND strftime('%Y-%m', data_conclusao) = strftime('%Y-%m', 'now')
                THEN valor_servico ELSE 0 END), 0), 2) AS faturamento_servicos_mes
        FROM servico
    """).fetchone()

    return {**dict(prod), **dict(serv)}

if __name__ == "__main__":
    threading.Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{PORTA}")).start()
    uvicorn.run(app, host="127.0.0.1", port=PORTA)