"""
Bot Madridistas FR
Lit les canaux sources, trie avec Gemini, réécrit dans le style du canal
et programme les posts dans la file "Messages programmés" de Telegram.
Lancé toutes les ~10 minutes par GitHub Actions (voir .github/workflows/bot.yml).
"""
import asyncio
import json
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from google import genai
from google.genai import types
from telethon import TelegramClient
from telethon.sessions import StringSession

import config

ICI = Path(__file__).parent
FICHIER_ETAT = ICI / "state.json"
STYLE = (ICI / "style.md").read_text(encoding="utf-8")
TZ = ZoneInfo(config.FUSEAU)


# ------------------------------------------------------------------ état
def charger_etat():
    try:
        etat = json.loads(FICHIER_ETAT.read_text(encoding="utf-8"))
    except Exception:
        etat = {}
    etat.setdefault("derniers_ids", {})
    etat.setdefault("sujets_recents", [])   # [{"sujet":..., "ts":...}]
    etat.setdefault("en_attente", [])       # infos gardées, pas encore programmées
    etat.setdefault("compteur", {"jour": "", "nb": 0})
    etat.setdefault("dernier_creneau", None)
    return etat


def sauver_etat(etat):
    FICHIER_ETAT.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")


def maintenant():
    return datetime.now(TZ)


# ------------------------------------------------------------------ nettoyage
def nettoyer(texte):
    lignes = []
    for ligne in (texte or "").splitlines():
        bas = ligne.lower()
        if any(m in bas for m in config.MOTS_A_SUPPRIMER):
            continue
        if len(ligne.strip()) < 40 and any(re.search(p, bas) for p in config.SIGNATURES):
            continue
        ligne = re.sub(r"https?://\S+|t\.me/\S+", "", ligne)
        lignes.append(ligne)
    return "\n".join(lignes).strip()


# ------------------------------------------------------------------ Gemini
_client_ia = None


def ia(prompt, json_attendu=True, temperature=0.4, image=None):
    global _client_ia
    if _client_ia is None:
        _client_ia = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    cfg = types.GenerateContentConfig(
        temperature=temperature,
        response_mime_type="application/json" if json_attendu else "text/plain",
    )
    derniere_erreur = None
    for tour in range(3):
        for modele in config.MODELES_GEMINI:
            try:
                contenu = [types.Part.from_bytes(data=image, mime_type="image/jpeg"), prompt] if image else prompt
                rep = _client_ia.models.generate_content(model=modele, contents=contenu, config=cfg)
                texte = (rep.text or "").strip()
                return json.loads(texte) if json_attendu else texte
            except Exception as e:  # surcharge, quota, JSON cassé... -> on passe tout de suite au modèle suivant
                derniere_erreur = e
                print(f"[IA] {modele} (tour {tour + 1}) : {str(e)[:120]}")
        time.sleep(10 * (tour + 1))
    raise RuntimeError(f"Gemini indisponible : {derniere_erreur}")


def trier(infos, sujets_recents):
    """Note chaque info et repère les doublons."""
    liste = "\n\n".join(f"[{i['cle']}] (source {i['source']})\n{i['texte'][:1200]}" for i in infos)
    recents = "\n".join(f"- {s['sujet']}" for s in sujets_recents[-60:]) or "(aucun)"
    prompt = f"""Tu es le rédacteur en chef d'un canal Telegram 100 % Real Madrid pour des fans francophones.
Voici des posts récupérés sur d'autres canaux (certains en russe). Évalue chacun.

CE QUI COMPTE (garder) : tout ce qui concerne le Real Madrid, ses joueurs, son staff, son président,
ses matchs, son mercato, ses rivaux quand c'est lié au Real, et SES LÉGENDES (Cristiano Ronaldo, Benzema,
Modric, Kroos, Ramos, Marcelo, Casillas, Zidane...) même quand elles jouent ailleurs : leurs titres, records,
déclarations et anniversaires intéressent le public.
NOTE de 0 à 10 :
- 9-10 : annonce officielle du club, transfert/prolongation confirmé, blessure d'un titulaire, résultat d'un grand match, titre ou record d'une légende
- 7-8 : rumeur mercato sérieuse (média fiable), déclaration forte, stat marquante, compo d'un match
- 5-6 : info secondaire, débat de fans intéressant (à transformer en avis)
- 0-4 : pub, hors sujet, réaction vide (« GOAT », « incroyable »), info déjà connue, photo sans info
URGENT = true seulement pour : transfert ou prolongation officiel, blessure, annonce officielle, info énorme qui ne peut pas attendre.
TYPE : officiel | transfert | blessure | match | stat | declaration | legende | rumeur | avis | etat_esprit | autre
(etat_esprit = photo de légendes, moment symbolique, record ou déclaration inspirante qui se prête à un post sur la mentalité)
SUJET : 4 à 8 mots en français qui résument le fait (ex : « valverde meilleur joueur décembre »).
DOUBLON = true si le même fait est déjà dans la liste des sujets déjà traités, ou dans un autre post de ce lot
(dans ce cas garde doublon=false pour UN SEUL des posts identiques : le plus complet).

Sujets déjà traités récemment :
{recents}

Posts à évaluer :
{liste}

Réponds UNIQUEMENT en JSON : une liste d'objets
{{"cle": "...", "score": 0, "urgent": false, "type": "...", "sujet": "...", "doublon": false, "nb_sources": 1}}
(nb_sources = combien de posts de ce lot parlent du même fait)."""
    return ia(prompt, json_attendu=True, temperature=0.2)


def rediger(info, image=None):
    question = "Tu PEUX finir par une courte question, seulement si c'est un vrai débat." \
        if info["type"] in ("avis", "declaration", "rumeur") and random.random() < 0.25 \
        else "Ne termine PAS par une question."
    prompt = f"""{STYLE}

Type de l'info : {info['type']}{' (URGENTE)' if info['urgent'] else ''}
Consigne pour ce post : {question}
Texte source (peut être en russe, à traduire) :
\"\"\"{info['texte'][:2000]}\"\"\"

{"L'image qui accompagnera le post est jointe : regarde-la (texte écrit dessus, contexte, histoire) avant d'écrire." if image else ""}
Écris le post final, prêt à publier. Réponds uniquement avec le texte du post."""
    texte = ia(prompt, json_attendu=False, temperature=0.8, image=image)
    texte = texte.replace("**", "").strip().strip("`")
    if texte.lower().startswith("html"):
        texte = texte[4:].strip()
    return texte[:1020]  # limite des légendes de photo Telegram (1024)


# ------------------------------------------------------------------ créneaux
def dans_plage(dt):
    return config.HEURE_DEBUT <= dt.hour < config.HEURE_FIN


def prochain_creneau(etat, urgent=False):
    now = maintenant()
    if urgent:
        return None  # publication immédiate
    base = now + timedelta(minutes=random.randint(4, 12))
    if etat["dernier_creneau"]:
        dernier = datetime.fromisoformat(etat["dernier_creneau"])
        base = max(base, dernier + timedelta(minutes=random.randint(config.ECART_MIN, config.ECART_MAX)))
    if base.minute % 15 == 0:  # jamais pile 00/15/30/45
        base += timedelta(minutes=random.randint(1, 6))
    if not dans_plage(base):
        jour = base.date() if base.hour < config.HEURE_DEBUT else base.date() + timedelta(days=1)
        base = datetime(jour.year, jour.month, jour.day, config.HEURE_DEBUT, tzinfo=TZ) + timedelta(
            minutes=random.randint(0, 35))
    return base.replace(second=0, microsecond=0)


# ------------------------------------------------------------------ Telegram
async def recuperer_medias(client, source, msg_id):
    """Renvoie la liste des photos/vidéos (max 4) du post, album compris."""
    msg = await client.get_messages(source, ids=msg_id)
    if not msg or not msg.media:
        return []
    groupe = [msg]
    if msg.grouped_id:
        voisins = await client.get_messages(source, ids=list(range(msg_id - 9, msg_id + 10)))
        groupe = [m for m in voisins if m and m.grouped_id == msg.grouped_id]
    medias = []
    for m in groupe:
        if m.photo:
            medias.append(m.photo)
        elif m.video and (m.file.size or 0) < 40_000_000:
            medias.append(m.video)
    return medias[:4]


async def premiere_photo(client, info):
    """Télécharge la première photo du post source (pour que Gemini la voie)."""
    try:
        msg = await client.get_messages(info["source"], ids=info["msg_id"])
        if msg and msg.photo:
            return await client.download_media(msg.photo, file=bytes)
    except Exception as e:
        print(f"[photo] {e}")
    return None


async def publier(client, info, texte, quand):
    cible = "me" if config.MODE_TEST else config.CANAL_CIBLE
    medias = await recuperer_medias(client, info["source"], info["msg_id"])
    kwargs = {"parse_mode": "html"}
    if quand:
        kwargs["schedule"] = quand.astimezone(timezone.utc)
    if config.MODE_TEST:
        texte = f"🧪 TEST — note {info['score']}/10 · {info['type']} · prévu {quand:%H:%M} \n\n{texte}" if quand \
            else f"🧪 TEST — URGENT {info['score']}/10\n\n{texte}"
        kwargs.pop("schedule", None)
    if medias:
        await client.send_file(cible, medias if len(medias) > 1 else medias[0], caption=texte, **kwargs)
    else:
        await client.send_message(cible, texte, link_preview=False, **kwargs)


# ------------------------------------------------------------------ programme principal
async def main():
    etat = charger_etat()
    now = maintenant()
    jour = now.date().isoformat()
    if etat["compteur"]["jour"] != jour:
        etat["compteur"] = {"jour": jour, "nb": 0}

    # Nettoyage des vieux sujets et des infos expirées
    limite = (now - timedelta(hours=48)).timestamp()
    etat["sujets_recents"] = [s for s in etat["sujets_recents"] if s["ts"] > limite]
    expir = (now - timedelta(hours=config.EXPIRATION_HEURES)).timestamp()
    etat["en_attente"] = [i for i in etat["en_attente"]
                          if i["ts"] > expir and i.get("source") in config.SOURCES]

    client = TelegramClient(StringSession(os.environ["TG_SESSION"]),
                            int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"])
    await client.start()
    try:
        # 1) Collecte
        nouvelles = []
        for source in config.SOURCES:
            dernier = etat["derniers_ids"].get(source)
            depuis = now - timedelta(hours=2)
            async for msg in client.iter_messages(source, limit=60):
                if dernier and msg.id <= dernier:
                    break
                if not dernier and msg.date < depuis:
                    break
                texte = nettoyer(msg.message)
                if len(texte) < 25:  # photo d'album sans texte, réaction vide...
                    continue
                nouvelles.append({"cle": f"{source}:{msg.id}", "source": source, "msg_id": msg.id,
                                  "texte": texte, "ts": msg.date.timestamp()})
            derniers = await client.get_messages(source, limit=1)
            if derniers:
                etat["derniers_ids"][source] = derniers[0].id
        print(f"{len(nouvelles)} nouveaux posts récupérés")

        # 2) Tri par l'IA
        a_publier_tout_de_suite = []
        if nouvelles:
            notes = {n["cle"]: n for n in trier(nouvelles, etat["sujets_recents"]) if isinstance(n, dict)}
            for info in nouvelles:
                n = notes.get(info["cle"])
                if not n or n.get("doublon"):
                    continue
                score = int(n.get("score", 0)) + (1 if int(n.get("nb_sources", 1)) > 1 else 0)
                info.update(score=min(score, 10), urgent=bool(n.get("urgent")),
                            type=n.get("type", "autre"), sujet=n.get("sujet", ""))
                if score < config.SCORE_MIN:
                    continue
                etat["sujets_recents"].append({"sujet": info["sujet"], "ts": now.timestamp()})
                if info["urgent"] and score >= config.SCORE_URGENT:
                    a_publier_tout_de_suite.append(info)
                else:
                    etat["en_attente"].append(info)

        # 3) Urgences : publiées tout de suite
        for info in a_publier_tout_de_suite:
            if etat["compteur"]["nb"] >= config.MAX_POSTS_JOUR + 2:  # petite marge pour l'énorme
                break
            texte = rediger(info, await premiere_photo(client, info))
            await publier(client, info, texte, None)
            etat["compteur"]["nb"] += 1
            print(f"URGENT publié : {info['sujet']}")

        # 4) Le reste : programmé à des heures irrégulières
        etat["en_attente"].sort(key=lambda i: (-i["score"], -i["ts"]))
        horizon = now + timedelta(hours=config.HORIZON_HEURES)
        while etat["en_attente"] and etat["compteur"]["nb"] < config.MAX_POSTS_JOUR:
            quand = prochain_creneau(etat)
            if quand > horizon or quand.date() != now.date():
                break
            info = etat["en_attente"].pop(0)
            texte = rediger(info, await premiere_photo(client, info))
            await publier(client, info, texte, quand)
            etat["dernier_creneau"] = quand.isoformat()
            etat["compteur"]["nb"] += 1
            print(f"Programmé {quand:%H:%M} : {info['sujet']} ({info['score']}/10)")
    finally:
        await client.disconnect()
        sauver_etat(etat)


if __name__ == "__main__":
    asyncio.run(main())
