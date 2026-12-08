# laravel-bench

*[English version](README.md)*

La même petite API de blog écrite cinq fois : **Laravel Go** (bêta), **Laravel Rust** (bêta), **Laravel PHP** derrière php-fpm et derrière Octane, et **Go sans framework** avec `net/http` et `pgx`. Les cinq piles lisent les mêmes données PostgreSQL et sont mesurées de la même façon : requêtes par seconde, latence, CPU par requête (application et base), mémoire, débit de la file d'attente, code à écrire, temps de compilation.

La question de départ : l'annonce de Laravel promet « un bond d'un ordre de grandeur » face à Laravel PHP et une vitesse « très proche » de Laravel Rust. Est-ce vrai sur une API qui lit et écrit une base, et que coûte le framework face à pas de framework du tout ?

## Résultats

Médianes de 3 répétitions, tableau complet dans [results/SUMMARY.md](results/SUMMARY.md).

| | Laravel Go | Laravel Rust | Laravel PHP Octane | Laravel PHP-FPM | Go sans framework |
|---|---|---|---|---|---|
| Liste d'articles, req/s au maximum | 7 367 | 8 247 | 1 606 | 618 | 11 414 |
| Liste, latence p99 à 200 req/s | 1,9 ms | 1,6 ms | 7,1 ms | 15,8 ms | 1,3 ms |
| CPU applicatif par requête de liste à 200 req/s | 1,05 ms | 0,40 ms | 2,82 ms | 7,81 ms | 0,38 ms |
| `/health`, req/s | 91 258 | 182 515 | 10 082 | 3 809 | 210 430 |
| Mémoire au pic | 88 Mio | 84 Mio | 301 Mio | 177 Mio | 37 Mio |
| File d'attente, jobs/s avec un worker | 305 | 252 | 140 | 140 | 373 |
| Build release propre | 15,5 s | 62,1 s | n/a | n/a | 6,0 s |

<img src="results/charts/fr/list-scaling.svg" alt="Requêtes par seconde sur la liste selon le nombre de connexions simultanées" width="100%">

<img src="results/charts/fr/cpu-per-request.svg" alt="Millisecondes de CPU par requête de liste à 200 requêtes par seconde" width="100%">

<img src="results/charts/fr/radar.svg" alt="Radar multicritère par pile" width="100%">

Les autres graphiques sont dans [results/charts/fr](results/charts/fr) (versions anglaises dans [results/charts/en](results/charts/en)).

### Ce que disent les chiffres

- **« Un ordre de grandeur face à Laravel PHP »** : vrai face à php-fpm (11,9 fois sur la liste, 24 fois sur `/health`). Face à Octane, la façon de servir Laravel PHP quand la vitesse compte, c'est 4,6 fois sur la liste et 2,7 fois sur le CPU par requête.
- **« Très proche de Laravel Rust »** : en débit, oui (Laravel Go atteint 89 % de Laravel Rust sur la liste). En CPU, non : Laravel Go brûle 2,6 fois le CPU applicatif de Laravel Rust par requête, à peu près l'écart entre Octane et Laravel Go (2,7 fois).
- **Où part le CPU de Laravel Go** (pprof sous charge de liste, build avec `-tags pprof`) : environ un tiers dans l'ORM qui lit les lignes par réflexion. `reflect.Type.Implements` prend à lui seul 12,9 % : il tourne pour chaque colonne lue et sa réponse n'est jamais mise en cache ([db/values.go#L167](https://github.com/laravel/go-framework/blob/v0.2.0/db/values.go#L167)). Une expression régulière qui cherche `FOR UPDATE` dans chaque requête, pour envoyer les lectures aux réplicas, prend 4,4 % sur une installation sans réplica ([db/replicas.go#L240](https://github.com/laravel/go-framework/blob/v0.2.0/db/replicas.go#L240)). Ces chiffres valent pour la v0.2.0 : les deux points chauds sont corrigés sur la branche `0.x` par la [PR #473](https://github.com/laravel/go-framework/pull/473), fusionnée le 05/12/2026 et pas encore publiée.
- **php-fpm ouvre une connexion PostgreSQL par requête** avec la config par défaut de Laravel : 5 399 sessions pour 5 366 requêtes, et PostgreSQL brûle 6,2 ms de CPU par requête de liste contre 0,9 ms derrière Octane. Les connexions PDO persistantes font plus que doubler le débit de php-fpm ([results/extra](results/extra/README.md)).
- **Le SQL écrit à la main n'est pas plus rapide d'office.** La première requête de liste en Go sans framework mettait une sous-requête `count(*)` corrélée dans le `SELECT` avec un `OFFSET` : PostgreSQL l'exécutait aussi pour chaque ligne sautée, 1 980 fois pour la page 99 au lieu de 20. Paginer d'abord, compter ensuite, a réglé le problème ([apps/go-stdlib/NOTES.md](apps/go-stdlib/NOTES.md)). Le `withCount` de Laravel PHP génère la même sous-requête corrélée (1 980 exécutions à la page 99 dans `EXPLAIN ANALYZE`). Laravel Go et Laravel Rust envoient tous deux trois requêtes simples : les articles, leurs auteurs (`IN (...)`), puis le nombre de commentaires `GROUP BY post_id` (journal des requêtes de PostgreSQL, page 99).
- **Une colonne invalide dans un tri** (`/probe/naive-sort`) : Laravel Go panique dans l'ORM et le framework transforme la panique en 500. C'est documenté : [docs/models.md](https://github.com/laravel/go-framework/blob/v0.2.0/docs/models.md) demande de vérifier les noms de colonne venus de l'utilisateur avec une liste autorisée, ce que la sonde saute exprès ; Laravel Rust et Laravel PHP citent la colonne comme identifiant et PostgreSQL la refuse ; le Go sans framework l'interpole telle quelle, et seul le protocole étendu de pgx bloque les requêtes empilées.

## Ce qui est mesuré

Le contrat est dans [SPEC.md](SPEC.md) (en anglais). En bref :

| Route | Ce qu'elle fait |
|---|---|
| `GET /health` | répond `ok`, sans base : le plancher du framework |
| `GET /api/posts?page=N` | 20 articles publiés, auteur chargé d'avance, `comments_count`, page tirée entre 1 et 99 |
| `GET /api/posts/{id}` | un article, son auteur, ses commentaires et leurs auteurs |
| `POST /api/posts` | validation, une transaction, un job poussé sur la file en base |
| `GET /probe/naive-sort?col=X` | un tri volontairement naïf, pour voir ce que fait le framework d'une colonne invalide |

Chaque implémentation est idiomatique : routeur, validation, ORM avec chargement anticipé et file d'attente tels que les documente le framework. Mode production partout (build release, debug coupé, caches PHP et opcache). `bench/contract.py` vérifie que les cinq piles renvoient les mêmes données avant toute mesure.

Scénarios de charge ([oha](https://github.com/hatoo/oha) 1.17.0, 15 s chacun après une chauffe) :

- `health`, `show`, `create` à 64 connexions ;
- `list` à 1, 8, 32, 128 et 512 connexions simultanées (boucle fermée : aussi vite que le serveur répond) ;
- `list` à débit fixe de 200 et 1000 requêtes par seconde avec correction de latence (boucle ouverte : ce que verrait un utilisateur à ce trafic).

File d'attente : 20 000 jobs mis en file, puis vidés par un seul worker.

Chaque répétition fait passer les cinq piles en alternance, pour que la dérive thermique se répartisse sur toutes. Les résultats sont des médianes de 3 répétitions ; `results/raw/` garde chaque passe.

## Comment c'est mesuré

- **Matériel** : un portable, AMD Ryzen 9 8940HX (12 cœurs, 24 threads), 16 Go de RAM, Windows 11 + WSL2 (noyau 6.18), Docker 29.4, sur secteur.
- **Épinglage CPU** : l'application sur les CPU 0-7, PostgreSQL 18.6 (Docker) sur 8-15, le générateur de charge sur 16-23. Chacun a quatre cœurs physiques et leurs jumeaux SMT : ils ne se disputent jamais un cœur.
- **CPU par requête** : `utime + stime` de tout l'arbre de processus de l'application (`/proc/<pid>/stat`), ou du cgroup du conteneur pour php-fpm, divisé par les requêtes réussies. Le CPU de PostgreSQL vient du `cpu.stat` de son conteneur.
- **Mémoire** : RSS anonyme (`RssAnon`) sommé sur l'arbre de processus, échantillonné toutes les 200 ms. Les pages adossées à un fichier (le binaire, les bibliothèques partagées) sont exclues.
- **Versions** : Go 1.27.4, go.laravel.com v0.2.0, Rust 1.100.1, laravel-rust 0.2.0, PHP 8.6.0, Laravel 13.45.0, Octane 2.26.0 avec FrankenPHP 1.14.1, php-fpm avec nginx 1.29, PostgreSQL 18.6.
- **Pools** : 20 connexions à la base quand la pile a un pool. Octane tourne avec 8 workers, php-fpm avec 16 (`pm = static`).

## Limites

- Une machine, une campagne. WSL2 ajoute une couche de virtualisation : les chiffres absolus changeront sur un serveur, ce sont les rapports qui comptent.
- Pas de TLS, pas de reverse proxy hormis nginx pour php-fpm, client et serveur sur la même machine.
- Un portable est bruyant. Sur la liste à 32 connexions, Go sans framework va de 10 238 à 13 149 req/s selon la répétition. La première passe `/health` de Laravel Go a donné 18 178 req/s contre 91 258 et 102 572 ensuite : le portable était dans un état plus lent, et une boucle CPU fixe chronométrée avant chaque passe l'enregistre désormais ([results/extra](results/extra/README.md)). Les médianes sont publiées, chaque passe est gardée.
- Le jeu de données est petit (20 000 articles, 200 000 commentaires) et tient dans le cache de PostgreSQL : on mesure les piles, pas le disque.
- Laravel Go et Laravel Rust sont des premières bêtas. Ces chiffres décrivent la v0.2.0, pas ce que deviendront les frameworks.

## Reproduire

Il faut Docker, Go 1.27, Rust stable, Python 3, `psql`, et PHP 8.6 avec Composer pour les piles PHP.

```sh
make tools    # oha et scc dans tools/
make db       # PostgreSQL 18 dans Docker sur 127.0.0.1:55432
make build    # build de production de chaque pile
make verify   # chaque pile respecte SPEC.md
make bench    # campagne de charge, environ 70 minutes
make static   # temps de build, code écrit à la main, dépendances
make report   # results/SUMMARY.md et results/charts/*.svg
```

`BENCH_APP_CPUS`, `BENCH_LOAD_CPUS` et `PG_CPUS` changent la répartition des CPU sur une machine plus petite. Le workflow de CI vérifie le contrat de chaque pile sur un runner à 4 CPU.

## Organisation

```
SPEC.md            le contrat que chaque pile implémente
apps/<pile>/       une application par pile, avec NOTES.md (choix, pièges) et FILES.txt (fichiers écrits à la main)
db/                schéma, données déterministes, PostgreSQL dans Docker
bench/             contract.py, run.py (charge), static.py (builds, code), report.py (tableaux, graphiques)
results/           passes brutes, summary.json, SUMMARY.md, graphiques
```

## Licence

MIT. Les frameworks gardent leur propre licence.
