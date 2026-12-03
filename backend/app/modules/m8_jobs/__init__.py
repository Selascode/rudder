"""Module m8_jobs : purge RGPD des audios, transcriptions et saisies écrites (US-45).

m8 ne touche les tables d'aucun autre module : il lit et efface par les contrats de m2 (contenus
des dictées) et de m5 (état des devis), sous ``backoffice_user``.
"""
