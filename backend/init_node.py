# init_node.py
# Инициализация узла частной сети: создание Genesis block, сохранение транзакций
# на локальный диск и чтение блоков из локальных файлов.
#   python init_node.py
import json
import os

from block import MyTx
from blockchain import Blockchain
from wallet import Wallet

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "local")


def main():
    # 1. кошелёк владельца узла (ключи SECP256k1); на его адрес уходит стартовая эмиссия
    owner = Wallet.generate(login="owner")

    # 2. класс блокчейна: конструктор создаёт два пустых списка
    bc = Blockchain(DATA_DIR)
    print("Списки после конструктора:", bc.chain, bc.current_transactions)

    # 3. инициализация: блоков на диске нет -> создаётся Genesis block
    bc.initialize(owner.address)
    print("\nGenesis block:")
    print(json.dumps(bc.chain[0], ensure_ascii=False, indent=2))

    # 4. транзакция -> список необработанных транзакций -> сохранение на диск
    recipient = Wallet.generate()
    tx = MyTx.create(owner, recipient.address, "math_notes", "TRANSFER", 10, 0.1)
    bc.add_transaction(tx.to_dict())          # внутри вызывается save_transactions()
    print(f"\nТранзакция {tx.tx_id[:16]}… сохранена в {bc.tx_file}")

    # 5. чтение блоков и транзакций из локальных файлов
    blocks = bc.load_blocks()
    txs = bc.load_transactions()
    print(f"\nПрочитано с диска: блоков — {len(blocks)}, транзакций — {len(txs)}")
    print("Хэш блока из файла совпадает с цепочкой:", blocks[0]["hash"] == bc.chain[0]["hash"])
    print("Проверка целостности:", bc.validate_chain(blocks))


if __name__ == "__main__":
    main()
