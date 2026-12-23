# ============================================================
#  CONFIGURATION DU BOT MADRIDISTAS FR
#  Tout ce qui est ici peut être modifié sans toucher au reste.
#  Les clés secrètes NE SONT PAS ici : elles sont dans les
#  "Secrets" de GitHub (TG_API_ID, TG_API_HASH, TG_SESSION,
#  GEMINI_API_KEY).
# ============================================================

# Ton canal (là où le bot publie)
CANAL_CIBLE = "MadridistasFR"

# Canaux sources (le bot les lit, sans jamais y écrire)
SOURCES = ["realmadridcdf", "RealMadrid_Fra"]

# Fuseau horaire de référence (le tien)
FUSEAU = "America/Santo_Domingo"

# Plage de publication, en TON heure (3h -> 19h = 8h -> minuit en Afrique centrale)
HEURE_DEBUT = 3
HEURE_FIN = 19

# Nombre de posts par jour (urgences comprises)
MIN_POSTS_JOUR = 3
MAX_POSTS_JOUR = 10

# Écart entre deux posts programmés (en minutes) : tiré au hasard dans cet intervalle
ECART_MIN = 27
ECART_MAX = 105

# Le bot ne programme pas plus loin que ça à l'avance (en heures),
# pour que les infos restent fraîches
HORIZON_HEURES = 4

# Note minimale (sur 10) pour qu'une info soit gardée
SCORE_MIN = 6
# Note minimale pour qu'une info urgente parte tout de suite
SCORE_URGENT = 8

# Combien de temps une info non publiée reste en attente avant d'être jetée (heures)
EXPIRATION_HEURES = 10

# Modèle d'IA (Gemini, gratuit). Si le premier ne marche plus, le bot essaie le second.
MODELES_GEMINI = ["gemini-3.5-flash", "gemini-3.1-flash-lite"]

# Mode test : True = le bot envoie tout dans TES "Messages enregistrés"
# au lieu du canal. False = publication réelle (programmée).
MODE_TEST = False

# Toute ligne contenant un de ces mots est supprimée (pubs)
MOTS_A_SUPPRIMER = ["roobet", "играй и побеждай", "telega.io", "@suppor_10"]

# Lignes courtes de signature d'admins à supprimer (expressions régulières)
SIGNATURES = [r"mmg\s+mo[iï]se", r"\bsupr\b", r"^\W*mhd\W*$"]
