"""Module m6_documents : PDF figé du devis (US-29), envoi par email et lien public (US-32),
information RGPD du client final (US-44).

Il lit et marque les devis par le contrat de m5, et lit le logo par celui de m1 ; il n'écrit
que ses tables `lien_partage_devis` et `envoi_devis`.
"""

from app.modules.m6_documents.router import router

__all__ = ["router"]
