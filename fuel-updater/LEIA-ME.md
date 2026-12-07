# Atualizador de preços de combustível (Ride)
1. Crie um repositório no GitHub com estes arquivos, ative Settings > Pages (branch main, pasta raiz) e rode Actions > "Atualizar preços" > Run workflow.
2. Os JSON ficam em https://SEU-USUARIO.github.io/SEU-REPO/out/SP.json (um por UF) e se renovam toda segunda.
3. No mapa de exemplo, cole essa URL no campo "URL do JSON" ou carregue o arquivo.
Teste local: python3 atualizar_postos.py --csv arquivo.csv --coords revendedores.json
Se o download automático da ANP falhar (endereço mudou), baixe os CSVs no portal e use --csv.
Obs.: URL de download e API de revendedores NÃO foram testadas com a ANP real.
