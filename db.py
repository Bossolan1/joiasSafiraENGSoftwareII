import sqlite3

DB_PATH = "safira_joias.db"

def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
    finally:
        conn.close()

def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS tipo_joia (
                id_tipo_joia INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT UNIQUE NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tipo_produto (
                id_tipo_produto INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT UNIQUE NOT NULL
            );

            CREATE TABLE IF NOT EXISTS modelo_produto (
                id_modelo INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                fk_tipo_produto INTEGER NOT NULL,
                UNIQUE (nome, fk_tipo_produto),
                FOREIGN KEY (fk_tipo_produto) REFERENCES tipo_produto(id_tipo_produto) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS produto (
                id_produto INTEGER PRIMARY KEY AUTOINCREMENT,
                sku TEXT UNIQUE,
                nome TEXT NOT NULL,
                observacoes TEXT,
                material TEXT NOT NULL,
                banho TEXT,
                garantia_meses INTEGER NOT NULL DEFAULT 0 CHECK (garantia_meses >= 0),
                valor_custo REAL NOT NULL CHECK (valor_custo >= 0),
                valor_venda REAL NOT NULL CHECK (valor_venda >= 0),
                peso_gramas REAL NOT NULL CHECK (peso_gramas > 0),
                medida_mm REAL CHECK (medida_mm IS NULL OR medida_mm > 0),
                quantidade_estoque INTEGER NOT NULL DEFAULT 0 CHECK (quantidade_estoque >= 0),
                caminho_imagem TEXT, -- Opcional
                ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
                criado_em DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                atualizado_em DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

                fk_tipo_joia INTEGER NOT NULL,
                fk_tipo_produto INTEGER NOT NULL,
                fk_modelo INTEGER NOT NULL,

                FOREIGN KEY (fk_tipo_joia) REFERENCES tipo_joia(id_tipo_joia) ON DELETE RESTRICT,
                FOREIGN KEY (fk_tipo_produto) REFERENCES tipo_produto(id_tipo_produto) ON DELETE RESTRICT,
                FOREIGN KEY (fk_modelo) REFERENCES modelo_produto(id_modelo) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS servico (
                id_servico INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_cliente TEXT NOT NULL,
                telefone_cliente TEXT NOT NULL,
                descricao_servico TEXT NOT NULL,
                valor_servico REAL NOT NULL CHECK (valor_servico >= 0),
                status TEXT NOT NULL DEFAULT 'ORCAMENTO'
                    CHECK (status IN ('ORCAMENTO', 'EM_ANDAMENTO', 'CONCLUIDO', 'ENTREGUE', 'CANCELADO')),
                data_entrada DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                data_previsao TEXT, -- Formato YYYY-MM-DD
                data_conclusao DATETIME,

                fk_produto INTEGER,
                FOREIGN KEY (fk_produto) REFERENCES produto(id_produto) ON DELETE SET NULL
            );

            -- Dados iniciais básicos (só insere se ainda não existir)
            INSERT OR IGNORE INTO tipo_joia (nome) VALUES ('Joia'), ('Semijoia'), ('Bijuteria');
            INSERT OR IGNORE INTO tipo_produto (nome) VALUES ('Anel'), ('Brinco'), ('Colar'), ('Pulseira');
        """)