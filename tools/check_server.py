# check_server.py
# Проверка подключения к серверу владельца сети и совместимости форматов.
#
#   python tools/check_server.py                                  — только чтение (ничего не меняет)
#   python tools/check_server.py --keys ivan_keys.json            — плюс ваш баланс на сервере
#   python tools/check_server.py --keys ivan_keys.json --send --to <адрес> --item math_1 --action SELL --amount 5
#   python tools/check_server.py --vote <tx_id> --name full_node_ivan
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
import requests  # noqa: E402

from block import MyBlock, MyTx, check_transaction  # noqa: E402
from wallet import Wallet  # noqa: E402

OK, WARN, FAIL = "  [OK]  ", "  [!]   ", "  [FAIL]"


def short(obj, n=600):
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    return text if len(text) <= n else text[:n] + "\n  …"


def get_state(base):
    resp = requests.get(f"{base}/api_state.py", timeout=15)
    print(f"{OK} GET api_state.py → HTTP {resp.status_code}, {resp.headers.get('Content-Type')}")
    try:
        data = resp.json()
    except ValueError:
        print(f"{FAIL} Ответ не JSON. Начало ответа:\n{resp.text[:500]}")
        sys.exit(1)
    if isinstance(data, dict) and "chain" not in data and isinstance(data.get("data"), dict):
        print(f"{WARN} Данные лежат внутри ключа 'data' — узел это поддерживает")
        data = data["data"]
    return data


def check_state(data):
    print(f"\n== Состав ответа: {list(data.keys())}")
    chain, mempool = data.get("chain") or [], data.get("mempool") or []
    votes, balances = data.get("votes") or {}, data.get("balances")
    print(f"   блоков: {len(chain)}, транзакций в мемпуле: {len(mempool)}, "
          f"голосов: {len(votes)}, балансов: {len(balances) if isinstance(balances, dict) else 'нет'}")

    print("\n== Блоки")
    for b in chain:
        try:
            calc = MyBlock.from_dict(b).calculate_hash()
            mark = OK if calc == b.get("hash") else WARN
            note = "хэш совпадает с нашим calculate_hash" if mark == OK else \
                "хэш считается сервером иначе (лишние поля в блоке?)"
        except Exception as err:
            mark, note = FAIL, f"не разобрать блок: {err}"
        print(f"{mark} #{b.get('index')} {str(b.get('hash'))[:16]}… tx={len(b.get('transactions', []))} — {note}")
    if chain:
        print("   пример блока:\n" + short(chain[-1]))
        extra = set(chain[-1]) - {"index", "prev_hash", "transactions", "difficulty", "nonce", "hash"}
        if extra:
            print(f"{WARN} в блоке есть поля сверх интерфейса: {extra}")

    print("\n== Мемпул")
    for tx in mempool:
        rep = check_transaction(tx)
        bad = [c for c in rep["checks"] if c["status"] != "ok"]
        mark = OK if rep["valid"] else FAIL
        print(f"{mark} {str(tx.get('tx_id'))[:16]}… {tx.get('body', {}).get('action')} "
              + ("; ".join(f"{c['name']}: {c['detail']}" for c in bad) or "все проверки пройдены"))
    if mempool:
        print("   пример транзакции:\n" + short(mempool[0]))

    print("\n== Голоса и балансы")
    if votes:
        k = next(iter(votes))
        print(f"   формат голосов: {k[:16]}… → {votes[k]!r} (поддерживаются список имён и число)")
    if isinstance(balances, dict) and balances:
        k = next(iter(balances))
        print(f"   формат балансов: {k} → {balances[k]!r}")
    else:
        print(f"{WARN} сервер не отдаёт balances — средства проверяет сервер, узел покажет баланс по цепочке")
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default=os.environ.get("API_BASE", "http://sbxgkb.susu.ru/cgi-bin"))
    ap.add_argument("--keys", help="файл [логин]_keys.json")
    ap.add_argument("--send", action="store_true", help="отправить тестовую транзакцию (изменяет мемпул!)")
    ap.add_argument("--to"), ap.add_argument("--item", default="test_item")
    ap.add_argument("--action", default="SELL", choices=["BUY", "SELL", "TRANSFER"])
    ap.add_argument("--amount", type=float, default=1.0), ap.add_argument("--fee", type=float, default=0.1)
    ap.add_argument("--vote", help="tx_id, за который проголосовать"), ap.add_argument("--name", default="full_node")
    args = ap.parse_args()
    base = args.server.rstrip("/")
    print(f"Сервер: {base}")

    try:
        data = check_state(get_state(base))
    except requests.RequestException as err:
        print(f"{FAIL} Нет соединения: {err}\n        Проверьте VPN/сеть вуза и адрес сервера.")
        sys.exit(1)

    wallet = None
    if args.keys:
        with open(args.keys, encoding="utf-8") as fh:
            wallet = Wallet.from_keys(json.load(fh))
        print(f"\n== Кошелёк {wallet.address}")
        bal = (data.get("balances") or {}).get(wallet.address)
        print(f"{OK if bal is not None else WARN} баланс на сервере: {bal}")

    if args.send:
        if not wallet or not args.to:
            sys.exit("Для --send нужны --keys и --to")
        tx = MyTx.create(wallet, args.to, args.item, args.action, args.amount, args.fee).to_dict()
        resp = requests.post(f"{base}/api_tx.py", json=tx, timeout=15)
        print(f"\n== Отправка транзакции {tx['tx_id'][:16]}… → HTTP {resp.status_code}: {resp.text[:300]}")
        in_pool = any(t.get("tx_id") == tx["tx_id"] for t in get_state(base).get("mempool") or [])
        print(f"{OK if in_pool else FAIL} транзакция {'появилась' if in_pool else 'НЕ появилась'} в мемпуле сервера")

    if args.vote:
        resp = requests.post(f"{base}/api_tx.py?action=vote",
                             json={"tx_id": args.vote, "node_name": args.name}, timeout=15)
        print(f"\n== Голос за {args.vote[:16]}… от {args.name} → HTTP {resp.status_code}: {resp.text[:300]}")


if __name__ == "__main__":
    main()
