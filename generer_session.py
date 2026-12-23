"""
À lancer UNE SEULE FOIS (dans Google Colab ou sur ton PC) pour connecter
le compte secondaire. Le script affiche une longue "clé de session" :
tu la colles dans le secret GitHub TG_SESSION. Ne la partage avec personne.
"""
from telethon.sync import TelegramClient
from telethon.sessions import StringSession

api_id = int(input("api_id : ").strip())
api_hash = input("api_hash : ").strip()

with TelegramClient(StringSession(), api_id, api_hash) as client:
    print("\n✅ Connecté en tant que :", client.get_me().first_name)
    print("\n===== TA CLÉ DE SESSION (à copier en entier) =====\n")
    print(client.session.save())
    print("\n===================================================")
