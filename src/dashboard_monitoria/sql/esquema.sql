-- Dúvidas registradas pela monitoria de um contact center.
-- Nomes comparados sem diferenciar maiúsculas: "Equipe A" e "equipe a" são a mesma equipe.

CREATE TABLE IF NOT EXISTS equipes (
    id          INTEGER PRIMARY KEY,
    nome        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    supervisor  TEXT
);

CREATE TABLE IF NOT EXISTS atendentes (
    id          INTEGER PRIMARY KEY,
    nome        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    equipe_id   INTEGER NOT NULL REFERENCES equipes(id),
    admissao    TEXT                     -- 'AAAA-MM-DD'; vazio quando a origem não informa
);

CREATE TABLE IF NOT EXISTS processos (
    id    INTEGER PRIMARY KEY,
    nome  TEXT NOT NULL UNIQUE COLLATE NOCASE,
    area  TEXT NOT NULL DEFAULT 'Sem área'
);

CREATE TABLE IF NOT EXISTS duvidas (
    id                INTEGER PRIMARY KEY,
    registrada_em     TEXT NOT NULL,     -- 'AAAA-MM-DD HH:MM'
    atendente_id      INTEGER NOT NULL REFERENCES atendentes(id),
    processo_id       INTEGER NOT NULL REFERENCES processos(id),
    tipo              TEXT NOT NULL CHECK (tipo IN ('duvida', 'erro')),
    canal             TEXT NOT NULL CHECK (canal IN ('chat', 'chamada', 'presencial')),
    minutos_resposta  INTEGER CHECK (minutos_resposta IS NULL OR minutos_resposta >= 0),  -- NULL = ainda sem resposta
    -- a mesma exportação da planilha pode ser importada de novo sem duplicar
    UNIQUE (registrada_em, atendente_id, processo_id, tipo)
);

CREATE INDEX IF NOT EXISTS ix_duvidas_data      ON duvidas (registrada_em);
CREATE INDEX IF NOT EXISTS ix_duvidas_atendente ON duvidas (atendente_id, processo_id);

-- Visão achatada usada por todas as consultas.
CREATE VIEW IF NOT EXISTS v_duvidas AS
SELECT d.id,
       d.registrada_em,
       date(d.registrada_em)                           AS dia,
       date(d.registrada_em, '-6 days', 'weekday 1')   AS semana,   -- segunda-feira da semana
       d.tipo,
       d.canal,
       d.minutos_resposta,
       a.id    AS atendente_id,
       a.nome  AS atendente,
       a.admissao,
       e.id    AS equipe_id,
       e.nome  AS equipe,
       p.id    AS processo_id,
       p.nome  AS processo,
       p.area
FROM duvidas d
JOIN atendentes a ON a.id = d.atendente_id
JOIN equipes    e ON e.id = a.equipe_id
JOIN processos  p ON p.id = d.processo_id;
