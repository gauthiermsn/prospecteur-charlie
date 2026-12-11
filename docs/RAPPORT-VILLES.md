# Rapport : tests réels par ville

Données chiffrées et anonymisées seulement (aucun nom de cabinet ni de personne).
Règles en vigueur : celles du 11 décembre 2026 (preuve forte pour les sites, voir CLAUDE.md).

## Toulouse 10 km (base de Gauthier, 2e test du 9/12/2026)

Mesure faite le 11/12/2026 sur une copie de la base, après un nettoyage **simulé** (pas encore appliqué)
et un nouveau rattachement à l'Annuaire Santé (61 requêtes).

Nettoyage simulé : 15 sites « trouvés » revérifiés, **12 retirés** (3 renvoyaient vers une page refusée :
site public, région, page de parking ; 4 noms sans mot fort ; 5 sans aucune preuve), 3 gardés (2 par le nom
et le code postal, 1 par le SIREN sur les mentions légales). Retirés avec eux : 8 e-mails, 7 téléphones.

| Métier | Cabinets | Téléphone | E-mail | Site sûr | Décideur | Annuaire officiel |
|---|---:|---:|---:|---:|---:|---:|
| notaire | 17 | 1 (6 %) | 1 (6 %) | 1 (6 %) | 17 (100 %) | - |
| avocat | 21 | 1 (5 %) | 1 (5 %) | 1 (5 %) | 21 (100 %) | 17 (81 %) |
| expert-comptable | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 14 (82 %) | - |
| agent immobilier | 17 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 15 (88 %) | - |
| courtier | 17 | 1 (6 %) | 1 (6 %) | 1 (6 %) | 15 (88 %) | - |
| médecin | 80 | 30 (38 %) | 0 (0 %) | 0 (0 %) | 78 (98 %) | 61 (76 %) |
| dentiste | 16 | 1 (6 %) | 0 (0 %) | 0 (0 %) | 16 (100 %) | 11 (69 %) |
| pharmacie | 16 | 13 (81 %) | 0 (0 %) | 0 (0 %) | 16 (100 %) | 13 (81 %) |
| ingénierie | 16 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 15 (94 %) | - |
| **Total** | 217 | 47 (22 %) | 3 (1 %) | 3 (1 %) | 207 (95 %) | 102 |

Le faux courtier (bourse et change) d'une ancienne sélection est caché (et compté).

**Annuaire Santé (médecins et dentistes)** : 72 rattachés sur 96 (75 %), contre 8 médecins sur 80 avant.
- par le nom dans le même code postal (nom de naissance ou d'usage, premier prénom) : 59 ;
- par le nom et le prénom, seuls dans le département : 10 ;
- par le SIREN ou le SIRET : 3 ;
- pas rattachés : 22 absents du département (plus en activité, ou installés ailleurs), 2 sociétés sans
  SIREN ni nom dans leur code postal.

**Limites** : ce test était sans clé Serper et avec OpenStreetMap surchargé, d'où très peu de sites.
Les téléphones viennent surtout de l'Annuaire Santé (44 cabinets sur 47).
