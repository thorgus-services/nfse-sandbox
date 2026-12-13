# Current State: 010-verificacao-final-readme

- **Active Feature:** specs/010-verificacao-final-readme
- **SDD Phase:** implementation
- **Progress:** 4/7 tasks completed
- **Last Commit:** feat(010-verificacao-final-readme): smoke mTLS e --no-mtls sobre socket real [T04]
- **Sensor Status:** Clean

## Immediate Next Step
- T05 - Cross-check independente `xmllint` do corpus commitado
  (`scripts/xmllint_check.sh` novo, sem tocar `README.md`)

## Critical Context (Do Not Forget)
- Same milestone as the previous cycle: **v1.0 — Simulador NFS-e Nacional**.
- Fase 7 do plano: verificação + documentação, **sem funcionalidade nova**.
- T04 (2026-12-13): `scripts/smoke_socket.py` novo (uvicorn em subprocesso `spawn`, não
  `TestClient`), gera CA/emitente/servidor com `certs.generate` em `TemporaryDirectory`,
  monta `Settings` e chama `uvicorn.run(create_app(settings), **opcoes_do_servidor(settings))`
  no filho. Confere: (a) mTLS com `emitente.crt/key` → 201 `tipoAmbiente=2`; (b) sem
  certificado → Sefin 403 `E1209` e ADN 400 `E2210`, sempre JSON (handshake `OPTIONAL`);
  (c) `--no-mtls` + DPS assinada pelo emitente do cenário → 201. Dois cenários com diretórios
  e bancos separados. `tests/integration/scripts/test_smoke_socket.py` marcado
  `integration`+`slow`, roda o script via subprocesso (exit 0 + 2 linhas `ok:`).
  `uv run scripts/smoke_socket.py` verde.
- Pitfall T04: `uvicorn.run(**opcoes)` falha no `ty` quando o dict vem de
  `{**opcoes_do_servidor(...), "log_level": ...}` (valor vira `Any | str`); copie o dict de
  retorno e atribua `opcoes["log_level"] = "warning"` para manter `dict[str, Any]`.
- Pitfall T04/T06: `examples/requests/*.json` são snapshots assinados com chave efêmera e
  **não** replayáveis via `curl` contra uma instância com certificados de `gen_certs.py`.
- Pitfall T05: o pacote XSD 1.01 tem o defeito `TSSerieDPS` (`^0{0,4}\d{1,5}$`) — o
  `xmllint` cru rejeita `serie`; validar 1.01 contra cópia temporária com o patch de
  `core/xsd.py` (`0{0,4}[0-9]{1,5}`), nunca reescrever `docs/official/`.
- T03 (2026-12-13): `tests/unit/test_catalogo_erros_auditoria.py` novo, com tabela curada
  `CODIGO -> raisers`. Guarda: (a) `set(tabela) == CODIGOS_CONTRATO - {E2246,E2247}`;
  (b) cada raiser vive em `nfse_sandbox.*` e `.codigo` coincide; (c) cada código é
  exercitado por algum teste fora do arquivo de auditoria. Nenhum órfão encontrado. 878
  unit tests verdes.
- T02 (2026-12-13): `cov` em `[tool.taskipy.tasks]`
  (`--cov=src/nfse_sandbox/core --cov-fail-under=80 -m 'not slow'`) e `"uv run task cov"`
  em `.harness/config.json` (`sensors.pre-push`). Medido: 2356 stmts / 50 miss → **97.88%**.
- Branch: `chore/010-verificacao-final-readme` (criada de `origin/main` atualizado).
