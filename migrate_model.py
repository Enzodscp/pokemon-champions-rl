"""Adapte un ancien modèle à la taille d'observation actuelle (config.N_FEATURES) SANS le réentraîner.

Les nouvelles entrées sont ajoutées à la fin avec un poids de 0 : le modèle se comporte d'abord
comme avant, puis apprend à s'en servir. Fonctionne depuis n'importe quelle ancienne taille (111, 112...).

  python migrate_model.py models/ppo_bss.zip models/ppo_bss_v9.zip
Puis entraîne avec --resume models/ppo_bss_v9 (ou copie le fichier sur ppo_bss.zip après sauvegarde,
pour que lancer.bat le reprenne).
"""
import io
import sys
import zipfile

import torch

import config

NEW = config.N_FEATURES


def load(raw):
    try:
        return torch.load(io.BytesIO(raw), map_location="cpu", weights_only=False)
    except TypeError:  # vieux torch sans weights_only
        return torch.load(io.BytesIO(raw), map_location="cpu")


def pad(obj, old):
    if torch.is_tensor(obj):
        if obj.ndim == 2 and obj.shape[1] == old:
            return torch.cat([obj, torch.zeros(obj.shape[0], NEW - old, dtype=obj.dtype)], dim=1)
        return obj
    if isinstance(obj, dict):
        return {k: pad(v, old) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return type(obj)(pad(v, old) for v in obj)
    return obj


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, dst = sys.argv[1], sys.argv[2]
    with zipfile.ZipFile(src) as zin:
        policy = load(zin.read("policy.pth"))
        old = policy["mlp_extractor.policy_net.0.weight"].shape[1]
    if old == NEW:
        sys.exit(f"Ce modèle a déjà {NEW} entrées : rien à migrer.")
    if old > NEW:
        sys.exit(f"Ce modèle a {old} entrées, plus que le code actuel ({NEW}) : mauvais config.py ?")
    print(f"Migration {old} -> {NEW} entrées")

    n_changed = 0
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename in ("policy.pth", "policy.optimizer.pth"):
                buf = io.BytesIO()
                torch.save(pad(load(data), old), buf)
                data = buf.getvalue()
                n_changed += 1
            zout.writestr(item.filename, data)
    if n_changed == 0:
        sys.exit("Aucun fichier de poids trouvé dans ce zip : est-ce bien un modèle de train.py ?")
    print(f"Modèle migré : {dst}")

    try:  # vérification : le nouveau modèle se charge et répond
        from stable_baselines3 import PPO
        import policy as _policy  # noqa: F401
        model = PPO.load(dst, device="cpu")
        obs = {"observation": torch.zeros(1, NEW), "action_mask": torch.ones(1, 26)}
        with torch.no_grad():
            model.policy.forward(obs, deterministic=True)
        print(f"Vérification OK : le modèle se charge et prend {NEW} entrées.")
    except Exception as exc:
        print("ATTENTION, vérification échouée :", repr(exc))
        print("Envoie-moi ce message ; en dernier recours, repars sans --resume.")


if __name__ == "__main__":
    main()
