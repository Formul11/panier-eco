import datetime
import json
import pathlib
import tempfile
import unittest

from prix_supermarches import construire_flux, est_alimentaire


class PrixSupermarchesTest(unittest.TestCase):
    def test_reconnait_les_aliments_sans_inclure_les_produits_non_alimentaires(self):
        self.assertTrue(est_alimentaire('Filet de saumon frais'))
        self.assertTrue(est_alimentaire('Fromage blanc', 'Produits frais'))
        self.assertFalse(est_alimentaire('Casque de ski enfant'))
        self.assertFalse(est_alimentaire('Mug de Noel'))
        self.assertFalse(est_alimentaire('Balance de cuisine Teckel'))
        self.assertFalse(est_alimentaire('Friteuse sans huile'))
        self.assertFalse(est_alimentaire('Collier en or avec quartz poire'))

    def test_construit_le_flux_des_offres_alimentaires_valides(self):
        maintenant = datetime.datetime(2026, 11, 29, tzinfo=datetime.timezone.utc)
        with tempfile.TemporaryDirectory() as temporaire:
            racine = pathlib.Path(temporaire)
            pages = racine / 'pages'
            pages.mkdir()
            catalogue_id = 'catalogue-carrefour'
            (racine / 'bonial.json').write_text(
                json.dumps({
                    'enseignes': {
                        'Carrefour': {
                            'brochures': {
                                'publisher': [{
                                    'contentId': catalogue_id,
                                    'title': 'Promotions',
                                    'validFrom': '2026-11-20T00:00:00+00:00',
                                    'validUntil': '2026-12-10T00:00:00+00:00',
                                }, {
                                    'contentId': 'catalogue-expire',
                                    'validUntil': '2026-11-28T00:00:00+00:00',
                                }, {
                                    'contentId': 'catalogue-futur',
                                    'validFrom': '2026-12-01T00:00:00+00:00',
                                    'validUntil': '2026-12-10T00:00:00+00:00',
                                }],
                            },
                        },
                    },
                }),
                encoding='utf-8',
            )
            (pages / f'{catalogue_id}.json').write_text(
                json.dumps({
                    'titre': 'Promotions',
                    'pages': [{
                        'produits': [{
                            'n': 'Filet de saumon frais',
                            'p': 8.5,
                            'u': 'Le kg',
                            'img': 'https://example.test/saumon.jpg',
                        }, {
                            'n': 'Casque de ski enfant',
                            'p': 19.99,
                        }, {
                            'n': 'Fromage blanc',
                            'p': None,
                        }],
                    }],
                }),
                encoding='utf-8',
            )
            for identifiant, nom in (
                ('catalogue-expire', 'Yaourt nature'),
                ('catalogue-futur', 'Pommes'),
            ):
                (pages / f'{identifiant}.json').write_text(
                    json.dumps({
                        'pages': [{
                            'produits': [{'n': nom, 'p': 1.25}],
                        }],
                    }),
                    encoding='utf-8',
                )
            (racine / 'tiendeo').mkdir()
            tiendeo_id = '123456'
            (racine / 'tiendeo' / f'{tiendeo_id}.json').write_text(
                json.dumps({
                    'titre': 'Supers promos',
                    'pages': [{
                        'produits': [{
                            'n': 'Yaourt nature',
                            'p': 1.25,
                            'u': 'Le lot',
                        }],
                    }],
                }),
                encoding='utf-8',
            )
            donnees = json.loads(
                (racine / 'bonial.json').read_text(encoding='utf-8')
            )
            donnees['tiendeo'] = {
                'FR': {
                    'e-leclerc': {
                        'brochures': {
                            'publisher': [{
                                'id': tiendeo_id,
                                'title': 'Supers promos',
                                'validFrom': '2026-11-20T00:00:00Z',
                                'validUntil': '2026-12-10T00:00:00Z',
                                'url': 'https://www.tiendeo.fr/Catalogues/123456',
                            }],
                        },
                    },
                },
            }
            (racine / 'bonial.json').write_text(
                json.dumps(donnees),
                encoding='utf-8',
            )

            flux = construire_flux(racine, maintenant)

        self.assertEqual(len(flux['produits']), 2)
        produit = next(p for p in flux['produits'] if p['enseigne'] == 'Carrefour')
        self.assertEqual(produit['enseigne'], 'Carrefour')
        self.assertEqual(produit['nom'], 'Filet de saumon frais')
        self.assertEqual(produit['prix'], 8.5)
        self.assertEqual(produit['prixUnitaire'], 'Le kg')
        self.assertEqual(produit['fin'], '2026-12-10T00:00:00+00:00')
        self.assertIn(catalogue_id, produit['url'])
        leclerc = next(p for p in flux['produits'] if p['enseigne'] == 'E.Leclerc')
        self.assertEqual(leclerc['source'], 'Tiendeo')
        self.assertIn('tiendeo.fr', leclerc['url'])


if __name__ == '__main__':
    unittest.main()
