using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.UI;
using UnityEngine.UI;

namespace Forge.Bataille
{
    // L'écran de la bataille : le rapport des forces en haut, le temps à droite, ce qui arrive à gauche, les troupes du joueur et leurs ordres en bas, un fanion au-dessus de chaque troupe, et la fin.
    // Le champ reste au milieu. Tant qu'il ne s'est pas dressé, un voile dit où l'on va ; s'il ne peut pas s'ouvrir, il dit pourquoi et rend la carte.
    [RequireComponent(typeof(ChampDeBataille)), DefaultExecutionOrder(60)] // après la main et la caméra
    public sealed class PosteDeLaBataille : MonoBehaviour
    {
        public const string NOM = "Écran de la bataille", VOILE = "Voile", ENGAGER = "Engager la bataille", ASSAILLIR = "Donner l'assaut", DEFENDRE = "Défendre la ville", REVOIR = "Revoir la bataille", CADRE = "Cadre de choix"; const float LEVER = .8f, REGARD = .45f, DIT = 3.2f; // en secondes : le voile qui se lève ; ce qu'on regarde une troupe avant que sa fiche ne s'ouvre ; ce que reste un refus

        public Canvas Toile { get; private set; } public RectTransform Cadre { get; private set; } public BalanceDesForces Balance { get; private set; } public CartesDesTroupes Cartes { get; private set; } public BarreDesOrdres Ordres { get; private set; } public TempsDeBataille Temps { get; private set; } public AvisDeBataille Avis { get; private set; } public FinDeBataille Fin { get; private set; } public MenuDuJeu Menu { get; private set; }
        public bool Voilee => voile != null; public bool Cachee { get; private set; }

        ChampDeBataille champ; CanvasScaler echelle; CanvasGroup tout; FanionsDeBataille fanions; ReperesDeLaPlace reperes; TenueDeLaPlace tenue; Image voile; Text annonce, refus; RectTransform cadreDuRefus, cadreDuChoix; BoutonIcone issue, engager; CampMontre[] camps; int dernier, regardee = -1; OuvrageVise vise; float vue, dit, mesuree; Bulle fiche;

        void Awake()
        {
            champ = GetComponent<ChampDeBataille>(); var o = new GameObject(NOM, typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster), typeof(CanvasGroup)); o.transform.SetParent(transform, false); Cadre = (RectTransform)o.transform; tout = o.GetComponent<CanvasGroup>(); Toile = o.GetComponent<Canvas>(); Toile.renderMode = RenderMode.ScreenSpaceOverlay; Toile.sortingOrder = 10;
            echelle = o.GetComponent<CanvasScaler>(); echelle.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize; echelle.screenMatchMode = CanvasScaler.ScreenMatchMode.Expand; Tailler(MenuDuJeu.Taille); MenuDuJeu.Rappeler(); if (FindFirstObjectByType<EventSystem>() == null) new GameObject("Événements de la bataille", typeof(EventSystem), typeof(InputSystemUIInputModule)); Voiler();
        }
        void Tailler(int taille) { echelle.enabled = false; echelle.referenceResolution = EcranDuPays.REFERENCE * 100 / taille; echelle.enabled = true; }

        void Voiler()
        {
            var cadre = Pieces.Couvrir(Cadre, VOILE); voile = cadre.gameObject.AddComponent<Image>(); voile.color = Color.black; annonce = Pieces.Ecrire(cadre, "Annonce", "Les armées se rangent…", 0, 0, 1200, 120, Pieces.GRAND, Ton.Titre, TextAnchor.MiddleCenter, true); annonce.horizontalOverflow = HorizontalWrapMode.Wrap; Pieces.Ancrer(annonce.rectTransform, Pieces.CENTRE, 0, 0);
            issue = new BoutonIcone(cadre, 220, Pieces.BOUTON, 24).Regler(new Geste(TempsDeBataille.CARTE, "ModesDeCarte/politique", champ.Revenir, "Quitte le champ pour la carte.").Avec(TempsDeBataille.CARTE)); Pieces.Ancrer(issue.Cadre, Pieces.CENTRE, 0, 90); issue.Montrer(false);
        }
        void Devoiler()
        {
            if (voile == null) return; if (champ.Absence != null) { annonce.text = "Le champ ne peut pas s'ouvrir.\n" + TexteDuMonde.Absence(champ.Absence); issue.Montrer(true); return; } if (Balance == null) return;
            var c = voile.color; c.a -= Time.unscaledDeltaTime / LEVER; voile.color = c; annonce.color = new Color(annonce.color.r, annonce.color.g, annonce.color.b, Mathf.Clamp01(c.a * 2 - 1)); if (c.a <= 0) { Destroy(voile.gameObject); voile = null; }
        }

        // Le champ est dressé : les pièces connaissent ses troupes.
        void Ouvrir()
        {
            var b = champ.Bataille; int gauche = Mathf.Max(0, champ.Camp); camps = new CampMontre[2]; for (int k = 0; k < 2; k++) camps[k] = new CampMontre { Nom = champ.Dossier.Nom(k), Couleur = champ.Livrees[k].robe, Ecu = Blasons.De(champ.Dossier.Armes, champ.Dossier.Pays(k), champ.Dossier.Couleur(k)), AuDepart = b.Troupes.Where(t => t.Camp == k).Sum(t => t.HommesAuDepart) };
            if (champ.Main.Murs != null) { reperes = new ReperesDeLaPlace(Cadre, champ.Armees, champ.Main, champ.Terrain, b.Moyens.CoeurATenirS, ou => champ.Oeil.Montrer(ou, Mathf.Min(champ.Oeil.Distance, 90))); tenue = new TenueDeLaPlace(Cadre, champ.Camp < 0 ? (bool?)null : champ.Main.Murs.Assaille, b.Moyens.CoeurATenirS); }
            fanions = new FanionsDeBataille(Cadre, champ.Armees, champ.Main, camps.Select(c => c.Couleur).ToArray()); cadreDuChoix = SocleInterface.Cadre(Cadre, CADRE, 0, 0, 0, 0); cadreDuChoix.anchorMin = cadreDuChoix.anchorMax = cadreDuChoix.pivot = Vector2.zero; var fond = cadreDuChoix.gameObject.AddComponent<Image>(); fond.color = SocleInterface.Voile(.1f); fond.raycastTarget = false; Pieces.Habiller(Pieces.Couvrir(cadreDuChoix, "Bord"), Plaque.Foyer); cadreDuChoix.gameObject.SetActive(false);
            Balance = new BalanceDesForces(Cadre, b.Champ.Place != null); Balance.Poser(camps[gauche], camps[1 - gauche]); Temps = new TempsDeBataille(Cadre, champ.Meneur, champ.Revenir, () => Menu.Basculer()); Avis = new AvisDeBataille(Cadre, ou => champ.Oeil.Montrer(ou, Mathf.Min(champ.Oeil.Distance, 90)));
            Cartes = new CartesDesTroupes(Cadre, champ.Armees, champ.Main); bool joue = champ.Camp >= 0 && b.Etat == BatailleLue.EN_COURS; float dessus = Cartes.Nombre > 0 ? CartesDesTroupes.HAUTEUR + 16 : 0; Ordres = new BarreDesOrdres(Cadre, champ.Main, champ.Confier, dessus); Ordres.Cadre.gameObject.SetActive(joue);
            bool neuve = champ.Armees.Film.Temps <= 0; string nom = !joue ? REVOIR : champ.Main.Murs == null ? ENGAGER : champ.Main.Murs.Assaille ? ASSAILLIR : DEFENDRE; engager = new BoutonIcone(Cadre, 260, 46, 30).Regler(new Geste(nom, "Bataille/melee", champ.Meneur.Reprendre, new Bulle(nom, joue ? "Le combat commence ; vos ordres valent dès maintenant." : null, "Espace")).Avec(nom).Grave(joue)); Pieces.Ancrer(engager.Cadre, Pieces.BAS_MILIEU, 0, dessus + (joue ? 66 : 14)); engager.Montrer(neuve);
            cadreDuRefus = Pieces.Ancrer(SocleInterface.Cadre(Cadre, "Refus", 0, 0, 460, 32), Pieces.BAS_MILIEU, 0, dessus + 122); Pieces.Habiller(cadreDuRefus, Plaque.Infobulle); refus = Pieces.Ecrire(cadreDuRefus, "Pourquoi", "", 0, 0, 460, 32, Pieces.CORPS, Ton.Attention, TextAnchor.MiddleCenter); cadreDuRefus.gameObject.SetActive(false); champ.Refuse += Refuser;
            Menu = new MenuDuJeu(Cadre, Tailler, () => { if (Application.isEditor) champ.Revenir(); else Application.Quit(); }); voile.transform.SetAsLastSibling(); dernier = Rang(champ.Armees.Film);
        }

        // Le dernier pas que le film a fini de montrer.
        static int Rang(Film f) => f.Temps >= f.Fin ? f.Dernier : f.Intervalle;
        void Refuser(string pourquoi) { refus.text = Phrase(pourquoi); dit = DIT; }
        static string Phrase(string s) { s = s.Trim(); return s.Length == 0 ? s : char.ToUpper(s[0]) + s.Substring(1) + (s.EndsWith(".") ? "" : "."); }

        void Update()
        {
            if (Balance == null && champ.Main != null) Ouvrir(); Devoiler(); if (Balance == null) return; var film = champ.Armees.Film; var meneur = champ.Meneur; Compter(film); Annoncer(film);
            if (!champ.Main.automatique) Ecouter(Keyboard.current); if (engager.Cadre.gameObject.activeSelf && (!meneur.EnPause || film.Temps > 0)) engager.Montrer(false); Balance.Afficher(champ.Bataille.DureeMaximaleS - film.Temps, meneur.EnPause); Temps.Afficher(); Cartes.Afficher(); tenue?.Afficher(film.Issue != null && film.Temps >= film.Fin ? 0 : CoeurTenu(film)); string non = film.Issue != null ? "La bataille est finie." : null; Ordres.Afficher(champ.Menee, non); if (non != null && meneur.Finie) Ordres.Cadre.gameObject.SetActive(false); Avis.Vieillir(meneur.EnPause ? 0 : Time.unscaledDeltaTime);
            if (meneur.Absence != null && dit <= 0) Refuser("le monde ne répond pas"); dit -= Time.unscaledDeltaTime; if (cadreDuRefus.gameObject.activeSelf != dit > 0) cadreDuRefus.gameObject.SetActive(dit > 0); if (Fin == null && meneur.Finie) Finir(film.Issue);
        }

        void LateUpdate() // après la caméra
        {
            if (Balance == null) return; float k = Toile.scaleFactor; if (k != mesuree) { mesuree = k; Pieces.Remesurer(Toile); Ordres.Remesurer(); engager.Regler(engager.Geste); Fin?.Remesurer(); } reperes?.Suivre(champ.Ville.vue, k); fanions.Suivre(champ.Ville.vue, k, Time.unscaledDeltaTime, reperes?.Pris); bool tire = champ.Main.Cadre != null; if (cadreDuChoix.gameObject.activeSelf != tire) cadreDuChoix.gameObject.SetActive(tire); if (champ.Main.Cadre is Rect r) { cadreDuChoix.anchoredPosition = r.position / k; cadreDuChoix.sizeDelta = r.size / k; } Regarder();
        }

        // Ce que le monde compte de chaque camp à l'instant montré.
        void Compter(Film film)
        {
            foreach (var c in camps) c.Hommes = c.Morts = c.Blesses = c.Fuyards = 0; var etats = film.Pas(Rang(film)).Troupes; for (int i = 0; i < etats.Length; i++) { var c = camps[champ.Bataille.Troupes[i].Camp]; var e = etats[i]; c.Morts += e.Morts; c.Blesses += e.Blesses; c.Fuyards += e.Fuyards; c.Hommes += film.Temps >= film.Fin ? e.Hommes : champ.Armees.Hommes.Debout(i); }
        }

        // Depuis combien de temps l'assaillant tient la grand-place, à l'instant montré.
        static float CoeurTenu(Film f) => Mathf.Lerp(f.Pas(f.Intervalle).Place.CoeurTenuS, f.Pas(Mathf.Min(f.Intervalle + 1, f.Dernier)).Place.CoeurTenuS, f.Part);

        // Les faits d'un pas se disent quand le film l'a montré.
        void Annoncer(Film film)
        {
            for (int k = Rang(film); dernier < k;)
            {
                var p = film.Pas(++dernier); foreach (var f in p.Faits)
                {
                    bool ami = f.Troupe >= 0 && champ.Bataille.Troupes[f.Troupe].Camp == Mathf.Max(0, champ.Camp); var mot = f.Troupe >= 0 && f.Genre != FaitDeBataille.PORTE_BRISEE && f.Genre != FaitDeBataille.FEU ? MotsDeBataille.Fait(f, champ.Bataille.Troupes, ami) : MotsDeBataille.DeLaPlace(f, champ.Bataille.Camps[Mathf.Max(0, champ.Camp)].Assaillant);
                    if (mot is (string texte, string icone, Ton ton)) Avis.Dire(texte, icone, ton, f.Troupe >= 0 ? p.Troupes[f.Troupe].Place : Lieu(f), p.Pas * film.PasS);
                }
            }
        }
        Vector2 Lieu(FaitDeBataille f) { var place = champ.Bataille.Champ.Place; if (place == null || f.Cible < 0) return Vector2.zero; return f.Genre == FaitDeBataille.BRECHE && f.Cible < place.Pans.Length ? (place.Pans[f.Cible].A + place.Pans[f.Cible].B) / 2 : f.Cible < place.Portes.Length ? place.Portes[f.Cible].Point : place.Coeur; }

        void Finir(IssueDeBataille i)
        {
            int moi = Mathf.Max(0, champ.Camp); bool gagne = i.Vainqueur == champ.Camp; var bilan = champ.Meneur.Lue.Camps; for (int k = 0; k < 2; k++) if (bilan[k].Bilan is BilanDeCamp b) { camps[k].Hommes = b.Restent; camps[k].Morts = b.Morts; camps[k].Blesses = b.Blesses; camps[k].Fuyards = b.Fuyards; }
            string titre = champ.Camp < 0 ? "Victoire : " + camps[Mathf.Max(0, i.Vainqueur)].Nom : gagne ? "Victoire" : "Défaite"; Fin = new FinDeBataille(Cadre, titre, champ.Camp < 0 || gagne ? "Bataille/victoire" : "Bataille/defaite", champ.Camp < 0 ? Ton.Titre : gagne ? Ton.Bon : Ton.Mauvais, MotsDeBataille.Issue(i.Regle, champ.Camp < 0 ? (bool?)null : gagne, champ.Bataille.Champ.Place == null ? (bool?)null : i.Vainqueur >= 0 && champ.Bataille.Camps[i.Vainqueur].Assaillant), camps[moi], camps[1 - moi], champ.Revenir, () => Fin.Montree = false);
        }

        // Une troupe qu'on regarde un moment dit ce que le monde en sait ; un mur ou une porte, ce qu'il en reste et ce qu'on y ferait.
        void Regarder()
        {
            bool ailleurs = champ.Main.automatique || champ.Main.Designee >= 0 || MainDeBataille.SurLInterface; int ici = ailleurs ? -1 : champ.Main.Survolee; var mur = ailleurs ? default : champ.Main.Vise; bool main = champ.Main.Choisies.Count > 0 && champ.Main.Mene(); if (ici != regardee || mur != vise) { regardee = ici; vise = mur; vue = 0; if (fiche != null) { Infobulle.Cacher(Toile, fiche); fiche = null; } } if (ici < 0 && mur.Rien || Mouse.current == null) return; vue += Time.unscaledDeltaTime; if (vue < REGARD || Mouse.current.rightButton.isPressed || Mouse.current.leftButton.isPressed) return;
            fiche = ici >= 0 ? CartesDesTroupes.Fiche(champ.Armees, champ.Main, ici) : champ.Main.Murs.Fiche(mur, champ.Armees.Scene, main); if (ici >= 0 && !mur.Rien && main) fiche.Ligne("Clic droit", champ.Main.Murs.Geste(mur).dit, Ton.Titre); Infobulle.Montrer(Toile, fiche, Mouse.current.position.ReadValue());
        }

        void Ecouter(Keyboard k)
        {
            if (k == null || Voilee || EcranDuPays.Saisie) return; var m = champ.Meneur; if (k.spaceKey.wasPressedThisFrame && !m.Finie) m.Basculer(); if (k.numpadPlusKey.wasPressedThisFrame || k.equalsKey.wasPressedThisFrame) m.Accelerer(); if (k.numpadMinusKey.wasPressedThisFrame || k.minusKey.wasPressedThisFrame || k.FindKeyOnCurrentKeyboardLayout("-")?.wasPressedThisFrame == true && !k.ctrlKey.isPressed) m.Ralentir();
            if (k.hKey.wasPressedThisFrame) Cacher(!Cachee); if (k.escapeKey.wasPressedThisFrame) { if (Cachee) Cacher(false); else if (Menu.Ouvert) Menu.Fermer(); else if (!champ.Main.Reculer()) Menu.Ouvrir(); }
        }
        // Le champ seul, sans rien dessus.
        public void Cacher(bool cachee) { Cachee = cachee; tout.alpha = cachee ? 0 : 1; tout.blocksRaycasts = tout.interactable = !cachee; }

        void OnDestroy() { if (champ != null) champ.Refuse -= Refuser; if (Toile != null) Destroy(Toile.gameObject); }
    }
}
