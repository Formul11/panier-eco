"""Extrait les prix alimentaires des catalogues nationaux déjà collectés."""

import datetime
import hashlib
import json
import math
import pathlib
import re
import unicodedata


ENSEIGNES = {
    'Carrefour': ('Carrefour', 'Carrefour'),
    'E-Leclerc': ('E.Leclerc', 'E-Leclerc'),
    'Intermarche': ('Intermarché', 'Intermarche'),
    'Lidl': ('Lidl Plus', 'Lidl'),
}

TIENDEO_ENSEIGNES = {
    'carrefour': 'Carrefour',
    'carrefour-market': 'Carrefour',
    'e-leclerc': 'E.Leclerc',
    'intermarche': 'Intermarché',
    'lidl': 'Lidl Plus',
}

MOTS_ALIMENTAIRES = (
    'alimentaire', 'alimentation', 'agneau', 'ail', 'amande', 'anchois',
    'aubergine', 'avocat', 'baguette', 'banane', 'barquette fraise',
    'bacon', 'beurre', 'biscuit', 'biscotte', 'boisson', 'boeuf',
    'bouillon', 'brioche', 'cafe', 'camembert', 'carotte', 'cereale',
    'charcuterie', 'chevre', 'chips', 'chocolat', 'chorizo', 'cidre',
    'citron', 'compote', 'confiture', 'conserve', 'couscous', 'crevette',
    'creme dessert', 'croissant', 'curry', 'dessert', 'dinde',
    'eau minerale', 'epice', 'escalope', 'farine', 'feuillet',
    'filet de saumon', 'filet mignon',
    'flan', 'foie gras', 'fromage', 'fruit', 'gateau', 'glace', 'gnocchi',
    'haricot', 'huile', 'jambon', 'jus', 'ketchup', 'lait',
    'lasagne', 'legume', 'lentille', 'madeleine', 'maquereau', 'miel',
    'moutarde', 'muesli', 'moule', 'nugget', 'oeuf', 'oignon',
    'olive', 'orange', 'pain', 'pamplemousse', 'pates', 'pesto', 'piment',
    'pizza', 'plat cuisine', 'poire', 'poireau', 'poisson', 'pomme',
    'pomme de terre', 'porc', 'potage', 'poulet', 'radis', 'raisins',
    'ratatouille', 'ravioli', 'riz', 'salade', 'sardine', 'sauce',
    'saumon', 'saucisse', 'saucisson', 'soupe', 'steak', 'sucre',
    'surgel', 'tarte', 'the ', 'thon', 'tomate', 'yaourt', 'viande',
    'vinaigre', 'volaille',
)

RAYONS_ALIMENTAIRES = (
    'alimentaire', 'boucherie', 'boulangerie', 'cave', 'charcuterie',
    'epicerie', 'fromagerie', 'fruits et legumes', 'marche frais',
    'poissonnerie', 'produits frais', 'surgeles', 'traiteur',
)

MOTS_NON_ALIMENTAIRES = (
    'air fryer', 'aspirateur', 'balance de cuisine', 'bague', 'bracelet',
    'cafetiere', 'casque', 'collier', 'cuiseur', 'friteuse',
    'machine a cafe', 'mug', 'pendentif', 'quartz', 'robot de cuisine',
    'zirconium',
)


def normaliser(texte):
    texte = texte.replace('œ', 'oe').replace('Œ', 'OE')
    texte = unicodedata.normalize('NFKD', texte)
    texte = ''.join(c for c in texte if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', ' ', texte.lower()).strip()


_MOTS_ALIMENTAIRES_NORMALISES = tuple(
    normaliser(mot) for mot in MOTS_ALIMENTAIRES
)
_RAYONS_ALIMENTAIRES_NORMALISES = tuple(
    normaliser(rayon) for rayon in RAYONS_ALIMENTAIRES
)
_MOTS_NON_ALIMENTAIRES_NORMALISES = tuple(
    normaliser(mot) for mot in MOTS_NON_ALIMENTAIRES
)


def est_alimentaire(nom, rayon=''):
    texte = normaliser(f'{rayon} {nom}')
    nom_normalise = normaliser(nom)
    if any(mot in nom_normalise for mot in _MOTS_NON_ALIMENTAIRES_NORMALISES):
        return False
    return any(
        re.search(r'(?<![a-z0-9])' + re.escape(mot) + r'(?![a-z0-9])', texte)
        for mot in _MOTS_ALIMENTAIRES_NORMALISES
    ) or any(
        re.search(r'(?<![a-z0-9])' + re.escape(rayon) + r'(?![a-z0-9])', texte)
        for rayon in _RAYONS_ALIMENTAIRES_NORMALISES
    )


def _date(valeur):
    if not isinstance(valeur, str) or not valeur.strip():
        return None
    try:
        resultat = datetime.datetime.fromisoformat(
            valeur.strip().replace('Z', '+00:00')
        )
    except ValueError:
        return None
    if resultat.tzinfo is None:
        resultat = resultat.replace(tzinfo=datetime.timezone.utc)
    return resultat.astimezone(datetime.timezone.utc)


def _produits(catalogue):
    for rayon in catalogue.get('rayons') or []:
        if not isinstance(rayon, dict):
            continue
        nom_rayon = str(rayon.get('nom') or '')
        for produit in rayon.get('produits') or []:
            if isinstance(produit, dict):
                yield produit, nom_rayon, None
    for numero, page in enumerate(catalogue.get('pages') or [], start=1):
        if not isinstance(page, dict):
            continue
        for produit in page.get('produits') or []:
            if isinstance(produit, dict):
                yield produit, '', numero


def _ajouter_catalogue(articles, contenu, brochure, enseigne, identifiant,
                       host, maintenant):
    debut = _date(brochure.get('validFrom'))
    fin = _date(brochure.get('validUntil'))
    if fin is None or fin <= maintenant or (debut is not None and debut > maintenant):
        return
    for brut, rayon, numero_page in _produits(contenu):
        nom = str(brut.get('n') or '').strip()
        prix = brut.get('p')
        if (
            not nom
            or not est_alimentaire(nom, rayon)
            or not isinstance(prix, (int, float))
            or not math.isfinite(prix)
            or prix <= 0
        ):
            continue
        unite = str(brut.get('u') or '').strip()
        cle_article = '|'.join(
            (enseigne, normaliser(nom), f'{float(prix):.2f}',
             normaliser(unite))
        )
        url = str(brochure.get('url') or '')
        if not url.startswith('https://'):
            chemin = (
                f'contentViewer/static/{identifiant}'
                if host == 'www.bonial.fr'
                else f'Catalogues/{identifiant}'
            )
            url = f'https://{host}/{chemin}'
        if numero_page is not None:
            separateur = '&' if '?' in url else '?'
            url += f'{separateur}page={numero_page}'
        article = {
            'id': hashlib.sha256(
                f'{identifiant}|{cle_article}'.encode('utf-8')
            ).hexdigest()[:20],
            'enseigne': enseigne,
            'nom': nom,
            'prix': round(float(prix), 2),
            'prixUnitaire': unite or None,
            'image': str(brut.get('img') or '') or None,
            'debut': debut.isoformat() if debut else None,
            'fin': fin.isoformat(),
            'url': url,
            'source': 'Tiendeo' if host == 'www.tiendeo.fr' else 'Bonial',
            'catalogue': str(contenu.get('titre') or brochure.get('title') or ''),
        }
        precedent = articles.get(cle_article)
        if precedent is None or article['fin'] > precedent['fin']:
            articles[cle_article] = article


def construire_flux(dossier_catalogues, maintenant=None):
    dossier_catalogues = pathlib.Path(dossier_catalogues)
    fichier_catalogues = dossier_catalogues / 'bonial.json'
    donnees = json.loads(fichier_catalogues.read_text(encoding='utf-8'))
    maintenant = maintenant or datetime.datetime.now(datetime.timezone.utc)
    if maintenant.tzinfo is None:
        maintenant = maintenant.replace(tzinfo=datetime.timezone.utc)
    maintenant = maintenant.astimezone(datetime.timezone.utc)

    articles = {}
    pages = dossier_catalogues / 'pages'
    for cle, (enseigne, slug) in ENSEIGNES.items():
        page_enseigne = (donnees.get('enseignes') or {}).get(cle) or {}
        brochures = (page_enseigne.get('brochures') or {})
        for brochure in (
            (brochures.get('viewer') or []) +
            (brochures.get('publisher') or [])
        ):
            if not isinstance(brochure, dict):
                continue
            identifiant = str(brochure.get('contentId') or '')
            if not identifiant:
                continue
            chemin = pages / f'{identifiant}.json'
            if not chemin.is_file():
                continue
            try:
                contenu = json.loads(chemin.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue

            _ajouter_catalogue(
                articles,
                contenu,
                brochure,
                enseigne,
                identifiant,
                'www.bonial.fr',
                maintenant,
            )

    tiendeo = (donnees.get('tiendeo') or {}).get('FR') or {}
    for slug, enseigne in TIENDEO_ENSEIGNES.items():
        brochures = ((tiendeo.get(slug) or {}).get('brochures') or {})
        for brochure in (
            (brochures.get('viewer') or []) +
            (brochures.get('publisher') or [])
        ):
            if not isinstance(brochure, dict):
                continue
            identifiant = str(brochure.get('id') or '')
            if not identifiant.isdigit():
                continue
            chemin = dossier_catalogues / 'tiendeo' / f'{identifiant}.json'
            if not chemin.is_file():
                continue
            try:
                contenu = json.loads(chemin.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            _ajouter_catalogue(
                articles,
                contenu,
                brochure,
                enseigne,
                identifiant,
                'www.tiendeo.fr',
                maintenant,
            )

    return {
        'maj': maintenant.isoformat(),
        'source': 'Catalogues nationaux Bonial et Tiendeo',
        'produits': sorted(
            articles.values(),
            key=lambda article: (
                article['enseigne'].casefold(),
                article['nom'].casefold(),
            ),
        ),
    }


def main():
    dossier = pathlib.Path('catalogues')
    flux = construire_flux(dossier)
    sortie = dossier / 'prix_supermarches.json'
    sortie.write_text(
        json.dumps(flux, ensure_ascii=False, separators=(',', ':')),
        encoding='utf-8',
    )
    print(f"Prix alimentaires de catalogue : {len(flux['produits'])}")


if __name__ == '__main__':
    main()
