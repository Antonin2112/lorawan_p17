| Élément | Contenu |
| --- | --- |
| Modèle | Wirnet iFemtoCell, KerOS 3.4.5, spf 3.1.0 |
| Gateway ID | `7276FF0039030772` |
| Configuration utilisée | Fichier `/user/spf/etc/global_conf_ttn_eu.json`, section `gateway_conf` : serveur = IP du Pi, ports 1700/1700 |
| **Particularité** | `global_conf.json` est recréé à chaque démarrage vers `global_conf_ttn_eu.json` : on modifie donc **ce fichier**, pas celui du plan EU868 |
| Sauvegarde | `global_conf_ttn_eu.json.orig` (configuration d’origine) |
| Logs | Pas de `logread` : vérifier côté Pi (tcpdump, MQTT) |

