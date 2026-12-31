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

namespace Forge.Montagne
{
    // L'écran de la ville : celui du pays, le même que sur la carte, dont le rail porte en plus les pages de la ville. Cette classe pose ses pièces, relit pour elles le livre, le plan et les
    // devis du monde, leur dit où mènent une maison, un lieu, une alerte ou une terre, et reçoit la souris et le clavier : un clic choisit un passant, une maison ou un ouvrage, et pendant
    // qu'on bâtit une parcelle libre ; Échap ferme ce qui est devant ; C revient à la carte. Tant que la cité ne s'est pas dressée, un voile dit où l'on va.
    [RequireComponent(typeof(CiteDeMontagne)), DefaultExecutionOrder(50)] // après la cité et ses rues
    public sealed class PosteDeLaCite : MonoBehaviour
    {
        public const string ENSEMBLE = "Vue d'ensemble", VOILE = "Voile", DEPART = "La carte s'ouvre…";
        const float RYTHME = .25f, PALIT = 3.5f, LEVER = .8f, ENTRE_DEUX_TERRES = 5, ENTRE_DEUX_GUERRES = 2; // en secondes : ce qui se relit d'une page qui bouge, les pays, les guerres ; la ville pâlit en 1 / PALIT
        const float DEVANT_LE_CAMP = 90, PLONGEE_SUR_LE_CAMP = 18, RECUL_DU_CAMP = 215; // en mètres et en degrés : d'où se voient ensemble le camp qui assiège et la ville
        const float REGARD = .06f, POSE = .25f; // en secondes : entre deux regards sous la souris ; ce qu'elle reste sur une chose avant que son infobulle ne s'ouvre
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(10);

        public EcranDuPays Ecran { get; private set; } public Volet Volet { get; private set; } public PageDePaix Paix { get; private set; } public ListeDesAffaires Affaires { get; private set; }
        public PagesDeLaVille Pages { get; private set; } public BarreDeLaCite Barre { get; private set; } public ReperesDeLaVille Reperes { get; private set; } public PlanDeConstruction Plan { get; private set; } // ces deux derniers, nuls tant que la cité ne s'est pas dressée
        public readonly EtatDeLaVille Etat = new EtatDeLaVille(); public Canvas Toile => Ecran.Toile;
        public bool Construit => Etat.Construit;
        public bool Voilee => voile != null; // la cité se dresse encore, ou son voile se lève
        // Tout ce que la page montrée lit est servi, et du jour que montre la cité.
        public bool AJour { get { long jour = cite.Etat?.Tick ?? 0; return cite.Etat != null && (!LitLeLivre || livre.AJour(jour)) && (!LitLePlan || plan.AJour(jour)) && (!LitLeDevis || Etat.Sujet == null || devis.AJour(jour)); } }

        readonly Relecture<LivreLu> livre = new Relecture<LivreLu>("livre"); readonly Relecture<QuartiersLus> plan = new Relecture<QuartiersLus>("plan"); readonly Relecture<DevisDeChantier> devis = new Relecture<DevisDeChantier>("devis");
        readonly Relecture<TerresDeLaCarte> terres = new Relecture<TerresDeLaCarte>("terres", ENTRE_DEUX_TERRES); readonly Relecture<GuerresLues> guerres = new Relecture<GuerresLues>("guerres", ENTRE_DEUX_GUERRES); readonly Queue<(string json, string nom)> consignes = new Queue<(string, string)>();
        CiteDeMontagne cite; VilleDeMontagne decor; CameraDeLaCite camera; HorlogeDeCarte horloge; CommandesDeVille commandes; IReadOnlyList<Page> duPays; Image voile; Text annonce; BoutonIcone issue; int refaite, deLaVille = -1, duMonde = -1, rang; string suivie; Dessous survole; Bulle dite; float regard, pose, relue, prochaine, pale; bool trace, retour, enVol; RecuIntention recu; (string vue, QuartiersLus plan, int cite) peinte;

        void Start()
        {
            cite = GetComponent<CiteDeMontagne>(); decor = GetComponent<VilleDeMontagne>(); camera = decor.vue.GetComponent<CameraDeLaCite>(); int port = cite.port; commandes = new CommandesDeVille(port); double pas = ReglagesDesVues.Charger().VitesseVille;
            horloge = gameObject.AddComponent<HorlogeDeCarte>(); horloge.port = port; horloge.SansPanneau = true; horloge.VitesseDeDepart = pas; horloge.Paliers = new[] { pas, 1, 2, 5, 10 }; horloge.Refus = RefusDuTemps;
            var temps = new ReglageDuTemps { Date = () => horloge.Absence == null ? horloge.Lue?.Date : null, JoursParSeconde = () => horloge.Absence == null ? horloge.Lue?.JoursParSeconde : null, Refus = RefusDuTemps, Basculer = horloge.Basculer, Regler = horloge.Regler, Vitesses = horloge.Paliers };
            Ecran = new EcranDuPays(transform, LecturePartie.Locale(port), temps, Depot.Local(port, () => Ecran?.Etat.Maison), NomsDesTerres.Local(port)); var toile = Ecran.Cadre; var main = Ecran.Main; if (FindFirstObjectByType<EventSystem>() == null) new GameObject("Événements de la cité", typeof(EventSystem), typeof(InputSystemUIInputModule));

            Pages = new PagesDeLaVille(Etat, new MainDansLaVille { Suivre = Parcourir, Viser = Mener, Passant = Suivre, Choisir = Etat.Choisir, Ordonner = Ordonner, Consigner = (json, nom) => consignes.Enqueue((json, nom)), Ouvrir = nom => Volet.Ouvrir(nom) });
            var pages = new PagesDuPays(Ecran.Etat, main); duPays = pages.Pages; Volet = new Volet(toile, duPays, Pages.Pages) { Change = Tourner }; Paix = new PageDePaix(Ecran.Etat, main, PageDePaix.Locale(port)); Affaires = new ListeDesAffaires(toile, Ecran.Etat, main);
            Barre = new BarreDeLaCite(toile, () => Volet.Basculer(PagesDeLaVille.VILLE), Revenir, Construire, Regarder, () => camera.Basculer());

            main.Voir = null; main.Garder = Garder; main.Ouvrir = Volet.Ouvrir; main.Regarder = (page, maison) => Volet.Montrer(pages.Regarder(page, maison), true); main.Onglet = Volet.Choisir; main.Recrire = Volet.Recrire; main.Paix = adverse => { Paix.Ouvrir(adverse); Volet.Montrer(Paix.Page); }; main.Chantier = MenerAuChantier; main.Siege = c => { if (c != cite.cellule || !MontrerLeCamp()) Garder(c); };
            main.Armee = id => { var a = Ecran.Etat.Ordres?.Armees.FirstOrDefault(x => x.Identifiant == id); if (a != null) Garder(a.CellId); }; Ecran.Mener = Repondre;
            Ecran.Vue.Regler(new Geste(ENSEMBLE, "Cabinet/centrer", () => camera.VueDEnsemble(false), new Bulle(ENSEMBLE, "Montre la ville entière, son château et la vallée.", "F"))); Voiler(); Afficher();
        }

        void Voiler()
        {
            var cadre = Pieces.Couvrir(Ecran.Cadre, VOILE); voile = cadre.gameObject.AddComponent<Image>(); voile.color = Color.black; annonce = Pieces.Ecrire(cadre, "Annonce", "La cité se dresse…", 0, 0, 1200, 120, Pieces.GRAND, Ton.Titre, TextAnchor.MiddleCenter, true); annonce.horizontalOverflow = HorizontalWrapMode.Wrap; Pieces.Ancrer(annonce.rectTransform, Pieces.CENTRE, 0, 0);
            issue = new BoutonIcone(cadre, 200, Pieces.BOUTON, 24).Regler(new Geste(BarreDeLaCite.CARTE, "ModesDeCarte/politique", Revenir, "Quitte la ville pour la carte de l'Europe.", "C").Avec(BarreDeLaCite.CARTE)); issue.Cadre.sizeDelta = new Vector2(BoutonIcone.Largeur(issue.Geste, 24, issue.Libelle), Pieces.BOUTON); issue.Regler(issue.Geste); Pieces.Ancrer(issue.Cadre, Pieces.CENTRE, 0, 90); issue.Montrer(false);
        }

        // La cité est dressée : les pages connaissent ses maisons, ses rues et son sol.
        void Ouvrir()
        {
            Plan = new GameObject("Plan de construction").AddComponent<PlanDeConstruction>(); Plan.transform.SetParent(transform, false); Plan.Preparer(decor.reglages, cite.Site, cite.Sol); Reperes = new ReperesDeLaVille(Ecran.Cadre, cite, decor.vue); if (camera != null) camera.Rue = (ou, cap) => CiteDeMontagne.DansLaRue(cite.Site, ou, cap);
            Etat.Site = cite.Site; Etat.MaisonSur = cite.MaisonSur; Etat.RuineSur = cite.RuineSur; Etat.Libre = cite.Libre; Etat.Foyers = lot => cite.Rues.Peuple?.Foyers(lot); Etat.Dehors = lot => cite.Rues.DehorsDe(lot).ToList();
            Etat.Suivi = cle => cite.Rues.Suivre(cle, out var p, out _, out string dit) ? (p, dit ?? "Au logis") : default; cite.Change += Refaire;
        }
        // Un lot s'est pris, une maison s'est élevée : le sol et ce qu'on a choisi le disent.
        void Refaire()
        {
            refaite++; if (trace) Plan.Refaire(cite.Libre); if (Etat.Cible == null) return; bool autre = Etat.Rejoindre(); Entourer(); if (autre && EstUnChoix(Volet.Montree)) Volet.Montrer(Pages.Choisie);
        }

        string RefusDuTemps() => horloge.Lue == null || horloge.Absence != null ? CabinetDeCarte.SANS_MONDE : retour ? DEPART : null;
        static Color Couleur(string id) => CabinetDeCarte.Couleurs?.Couleur(id) ?? CouleursDesPays.Repli(id);

        // --- À chaque image ------------------------------------------------------------------------------------------------------------------------

        void Update()
        {
            if (Ecran == null) return; Devoiler(); if (Plan == null && cite.Batie) Ouvrir(); double t = Time.realtimeSinceStartupAsDouble; Ecran.Lire(t); Lire((float)t); if (Volet.Montree == Paix.Page && Paix.Pas(t)) Volet.Recrire();
            // Une vitesse en chemin se pose avant que la carte ne prenne la sienne.
            if (retour && !horloge.ReglageEnVol) commandes.Retour();
            if (camera == null || !camera.automatique) { Ecouter(Mouse.current); Ecouter(Keyboard.current); }
            Afficher();
        }

        void Devoiler()
        {
            if (voile == null) return; if (cite.Absence != null && !cite.Batie) { annonce.text = "La cité ne peut pas s'ouvrir.\n" + TexteDuMonde.Absence(cite.Absence); issue.Montrer(true); return; } if (!cite.Batie) return;
            var c = voile.color; c.a -= Time.unscaledDeltaTime / LEVER; voile.color = c; annonce.color = new Color(annonce.color.r, annonce.color.g, annonce.color.b, Mathf.Clamp01(c.a * 2 - 1)); if (c.a <= 0) { Destroy(voile.gameObject); voile = null; }
        }

        bool LitLeLivre => Volet.Montree != null && (Volet.Montree.Nom == PagesDeLaVille.METIERS || Volet.Montree.Nom == PagesDeLaVille.GRAIN || Volet.Montree.Nom == PagesDeLaVille.CONSIGNES || LitLePlan && !EstUnChoix(Volet.Montree));
        bool LitLePlan => Volet.Montree != null && (Volet.Montree.Nom == PagesDeLaVille.PLAN || Volet.OngletMontre.Nom == PagesDeLaVille.PLACE);
        bool LitLeDevis => Etat.Cible != null && EstUnChoix(Volet.Montree);

        // Les pays et les guerres se relisent à leur rythme ; le livre, le plan et le devis, quand la page ouverte les montre, chaque jour du monde.
        void Lire(float t)
        {
            int port = cite.port; long cellule = cite.cellule; terres.Pas("terres", Ecran.Etat.Tick, t, () => { using (var c = new ClientGuerre(port, DELAI)) return c.LireTerres(); }); guerres.Pas("guerres", Ecran.Etat.Tick, t, () => { using (var c = new ClientGuerre(port, DELAI)) return c.LireGuerres(); });
            // Un ordre vient de recevoir sa réponse, parfois avant l'image qui suit son départ : la ville, son livre et le devis se relisent sans attendre.
            var depot = Ecran.Main.Depot; bool vole = depot.EnVol; if (depot.Recu != null && !ReferenceEquals(depot.Recu, recu)) { recu = depot.Recu; livre.Perimer(); devis.Perimer(); cite.Relire(); } if (enVol != vole) { enVol = vole; Etat.EnChemin = vole; Etat.Changer(); }
            if (consignes.Count > 0 && !vole) { var (json, nom) = consignes.Dequeue(); Ecran.Main.Ordonner(json, nom); } if (cite.Etat == null) return;

            long jour = cite.Etat.Tick; bool change = false; if (LitLeLivre || livre.EnVol) change |= livre.Pas("livre", jour, t, () => { using (var c = new ClientLivre(port, DELAI)) return c.Lire(cellule); }); if (LitLePlan || plan.EnVol) change |= plan.Pas("plan", jour, t, () => { using (var c = new ClientQuartiers(port, DELAI)) return c.Lire(cellule); });
            string sujet = LitLeDevis ? Etat.Sujet : null; if (sujet != null) { var (ouvrage, lot) = Etat.Cible.Value; string moi = cite.Etat.Joueur, usage = Etat.UsageDuDevis; change |= devis.Pas(sujet, jour, t, () => { using (var c = new ClientCite(port, DELAI)) return c.Deviser(cellule, moi, ouvrage, lot, usage); }); } else change |= devis.Pas(null, jour, t, null);
            if (change) { Etat.Livre = livre.Donnees; Etat.SansLivre = livre.Absence; Etat.Plan = plan.Donnees; Etat.SansPlan = plan.Absence; Etat.Devis = devis.Donnees; Etat.SansDevis = devis.Absence; if (Etat.Plan != null) Reperes?.Etiqueter(Etat.Plan.Points); Etat.Changer(); }
        }

        void Afficher()
        {
            string pays = Ecran.Etat.Couronne; Ecran.Afficher(terres.Donnees, guerres.Donnees, pays == null ? (Color?)null : Couleur(pays)); Ecran.Vue.Montrer(cite.Batie);
            var gens = cite.Rues != null ? cite.Rues.Metiers : null; if (!ReferenceEquals(Etat.Cite, cite.Etat) || !ReferenceEquals(Etat.Metiers, gens) || Etat.Suspendu != horloge.EnPause) { Etat.Cite = cite.Etat; Etat.Metiers = gens; Etat.Suspendu = horloge.EnPause; Etat.Changer(); }
            // Celui qu'on suit vit : sa page se relit plusieurs fois par seconde, comme celle des habitants d'une maison. La ville ne le connaît plus : sa page se ferme.
            if (Etat.Passant is long cle && cite.Rues.Peuple != null && Etat.Suivi(cle).p == null) Volet.Fermer(); if (Time.realtimeSinceStartup >= prochaine && Volet.Montree != null && (Volet.Montree == Pages.Passant || Volet.OngletMontre.Nom == PagesDeLaVille.HABITANTS && EstUnChoix(Volet.Montree))) { prochaine = Time.realtimeSinceStartup + RYTHME; Volet.Recrire(); }
            if (duMonde != Ecran.Etat.Version || deLaVille != Etat.Version) { duMonde = Ecran.Etat.Version; deLaVille = Etat.Version; Volet.Recrire(); } Volet.Afficher(); Affaires.Afficher(); Barre.Afficher(cite.Etat?.Nom, Construit, Volet.Montree?.Nom == PagesDeLaVille.PLAN, camera != null && camera.Marche); Peindre();
        }

        // Le plan ouvert, la ville pâlit comme une maquette, et chaque maison prend la teinte du mot que le monde dit de sa place.
        string Vue => Volet.Montree?.Nom == PagesDeLaVille.PLAN && Etat.Plan != null ? PagesDeLaVille.VueDe(Volet.OngletMontre) : null;
        void Peindre()
        {
            string vue = Vue; float voulu = vue != null ? 1 : 0; if (pale != voulu) { pale = Mathf.MoveTowards(pale, voulu, Time.unscaledDeltaTime * PALIT); VilleDeMontagne.Maquette = Mathf.SmoothStep(0, 1, pale); }
            var neuve = (vue, vue == null ? null : Etat.Plan, vue == null ? 0 : refaite); if (neuve == peinte) return; peinte = neuve; int k = vue == null ? -1 : Etat.Plan.Vues.FindIndex(x => x.Vue == vue); if (k < 0) cite.Peindre(null); else { var maisons = Etat.Plan.Maisons; cite.Peindre(lot => maisons.TryGetValue(lot, out var m) ? m.Classes[k] : -1); }
        }

        void LateUpdate() // après les rues et la caméra
        {
            if (Reperes == null) return; Instant i = default; Personne p = null; bool la = Etat.Passant is long cle && cite.Rues.Suivre(cle, out p, out i, out _) && i.dehors; Reperes.Afficher(Vue == ClientQuartiers.EAU, Panneaux, la ? (p, (Vector3)i.ou) : ((Personne, Vector3)?)null);
        }

        // Ce qui couvre la ville en ce moment.
        public IEnumerable<RectTransform> Panneaux => new[] { Ecran.Bandeau.Cadre, Ecran.Temps.Cadre, Ecran.Alertes.Cadre, Ecran.Alertes.Annonce, Volet.Rail, Volet.Cadre, Affaires.Cadre, Barre.Cadre }.Where(r => r.gameObject.activeInHierarchy);

        void OnDestroy() { VilleDeMontagne.Maquette = 0; if (cite != null) cite.Change -= Refaire; if (horloge != null) horloge.Refus = null; Ecran?.Detruire(); }

        // --- Ce que le joueur choisit ----------------------------------------------------------------------------------------------------------------

        bool EstUnChoix(Page page) => page != null && (page == Pages.Maison || page == Pages.Parcelle || page == Pages.Ouvrage || page == Pages.Passant);

        // La souris sur la ville, et non sur un panneau : elle éclaire ce qu'elle montre, et choisit d'un clic. Un bouton tenu tourne ou tire la vue : elle ne montre alors rien.
        void Ecouter(Mouse souris)
        {
            if (souris == null || Plan == null || Voilee) { Survoler(null); return; } Vector2 ou = souris.position.ReadValue(); bool dehors = ou.x < 0 || ou.y < 0 || ou.x > decor.vue.pixelWidth || ou.y > decor.vue.pixelHeight || EventSystem.current != null && EventSystem.current.IsPointerOverGameObject();
            if (!dehors && souris.leftButton.wasPressedThisFrame) Cliquer(ou); Survoler(dehors || souris.leftButton.isPressed || souris.rightButton.isPressed || souris.middleButton.isPressed ? (Vector2?)null : ou);
        }

        bool LePlan => Volet.Montree?.Nom == PagesDeLaVille.PLAN;
        // Ce qu'il y a sous un point de l'écran : le passant qui s'y tient, sinon le premier bâtiment, sinon la parcelle. Le plan ouvert, seules les maisons ont un mot. Hors des travaux, une parcelle libre ne se voit pas : elle
        // ne se montre pas non plus, sauf si une ruine y reste. Celui qui marche dans la rue regarde les gens et les maisons ; il ne bâtit pas.
        Dessous Sous(Vector2 ecran)
        {
            var vue = decor.vue; var rayon = vue.ScreenPointToRay(ecran); bool sol = camera.SousLaSouris(ecran, out var p); var cible = cite.Viser(rayon, sol ? p : (Vector3?)null, out float loin, out string commun); int? maison = cible is (ClientCite.MAISON, int lot) ? lot : (int?)null; bool debout = maison is int m && cite.MaisonSur(m) != null;
            if (LePlan) return new Dessous { Cible = debout ? cible : null };
            var passant = cite.Rues.Peuple == null ? null : cite.Rues.Viser(rayon, loin, 2 * Mathf.Tan(vue.fieldOfView * Mathf.Deg2Rad / 2) / vue.pixelHeight); if (passant != null) return new Dessous { Passant = passant.Cle };
            bool cachee = maison is int libre && !Construit && cite.RuineSur(libre) == null && cite.Libre(cite.Site.Lots[libre]) || camera.Marche && !debout; return new Dessous { Cible = cachee ? null : cible, Commun = commun };
        }

        // Un clic dans la ville choisit ce que la souris y montre ; le plan ouvert, la maison dont on veut le mot.
        public void Cliquer(Vector2 ecran)
        {
            if (Plan == null) return; var la = Sous(ecran); if (LePlan) Juger(la.Cible?.lot); else if (la.Passant is long cle) Suivre(cle); else Retenir(la.Cible); if (!la.Rien) { Eclairer(la); pose = float.MaxValue; } // sa page dit tout : l'infobulle se tait jusqu'à ce que la souris montre autre chose
        }

        // Ce qui est sous la souris s'entoure aussitôt, et se nomme dès qu'elle s'y arrête ; l'infobulle suit alors ce qu'il devient. Nul : elle ne montre rien de la ville.
        void Survoler(Vector2? ecran)
        {
            float t = Time.realtimeSinceStartup; if (ecran == null) { if (!survole.Rien) Eclairer(default); return; } if (t >= regard) { regard = t + REGARD; var la = Sous(ecran.Value); if (!la.Equals(survole)) Eclairer(la); } if (survole.Rien || t - pose < POSE) return;
            if (t >= relue) { relue = t + RYTHME; var neuve = Pages.SousLaSouris(survole, Vue); if (neuve?.EnTexte != dite?.EnTexte) { Taire(); dite = neuve; } } if (dite != null) Infobulle.Montrer(Toile, dite, ecran.Value);
        }
        void Eclairer(Dessous la) { survole = la; pose = Time.realtimeSinceStartup; relue = 0; Taire(); Plan.Survoler(la.Cible is (string ouvrage, int lot) && la.Cible != Etat.Cible && lot != Etat.Jugee ? cite.Contours(ouvrage, lot) : null); }
        void Taire() { if (dite != null) Infobulle.Cacher(Toile, dite); dite = null; }

        // Retient une maison, une parcelle ou un ouvrage : il s'entoure, et sa page s'ouvre. Rien : ce qu'on avait choisi se relâche.
        public void Retenir((string ouvrage, int lot)? cible) { if (cible == null) { if (EstUnChoix(Volet.Montree)) Relacher(); return; } Etat.Viser(cible); Entourer(); Volet.Montrer(Pages.Choisie); }
        void Suivre(long passant) { Etat.Suivre(passant); Plan.Choisir(null); Volet.Montrer(Pages.Passant); }
        // Ferme la page de ce qu'on a choisi ; pendant les travaux, elle rend la leur.
        void Relacher() { if (Construit) Volet.Ouvrir(PagesDeLaVille.TRAVAUX); else Volet.Fermer(); }
        void Juger(int? lot) { Etat.Jugee = lot; Etat.Changer(); Plan.Choisir(lot is int l ? cite.Contours(ClientCite.MAISON, l) : null); }
        void Entourer() { suivie = null; Plan.Choisir(Etat.Cible is (string ouvrage, int lot) ? cite.Contours(ouvrage, lot) : null); }

        // Le volet a tourné : ce que sa page ne dit plus se relâche. Les parcelles se montrent nues avec les travaux, et avec ce qu'on y choisit.
        void Tourner(Page avant)
        {
            var page = Volet.Montree; bool choix = EstUnChoix(page); if (!choix && (Etat.Cible != null || Etat.Passant != null)) Etat.Viser(null); if (page?.Nom != PagesDeLaVille.PLAN) Etat.Jugee = null; if (Plan == null) return; if (!choix) Entourer();
            bool batir = page?.Nom == PagesDeLaVille.TRAVAUX || choix && Construit; if (batir && !trace) { Plan.Refaire(cite.Libre); trace = true; } Plan.Montrer(batir); cite.MontrerLesFriches(!batir); Etat.Construit = batir;
        }

        public void Construire() { if (Construit) Volet.Fermer(); else if (Plan != null) Volet.Ouvrir(PagesDeLaVille.TRAVAUX); }
        public void Regarder() => Volet.Basculer(PagesDeLaVille.PLAN);
        void Ordonner() { if (Etat.Cible != null && !Ecran.Main.Depot.EnVol) Ecran.Main.Ordonner(Etat.Intention, Pages.Intitule()); }

        // --- Où mène une ligne -----------------------------------------------------------------------------------------------------------------------

        // Le premier lieu d'une ligne, puis le suivant à chaque clic de plus.
        void Parcourir(string cle, List<LieuDuLivre> lieux) { if (Plan == null) return; rang = cle == suivie ? (rang + 1) % lieux.Count : 0; Montrer(Traits(lieux[rang])); suivie = cle; }
        void Mener(string ouvrage, int lot) { if (Plan == null) return; Retenir((ouvrage, lot)); if (camera.Marche) camera.Basculer(); Cadrer(cite.Contours(ouvrage, lot)); }
        // Montre un lieu et l'entoure. `face` : d'où le regarder ; sinon, la vue garde son cap.
        public void Montrer(List<Vector2[]> traits, float? face = null) { suivie = null; Plan.Choisir(traits); if (camera.Marche) camera.Basculer(); Cadrer(traits, face); }

        // Ce qui montre un lieu au sol : le lot et sa maison, l'enceinte du château, ou un rond autour d'un point.
        List<Vector2[]> Traits(LieuDuLivre l)
        {
            if (l.Lot >= 0) return cite.Contours(ClientCite.MAISON, l.Lot); if (l.Nom == cite.Site.NomDeLaForteresse) { var cour = cite.Site.Terrasses.Find(t => t.Niveau == cite.Site.NiveauDeLaForteresse); if (cour != null) return new List<Vector2[]> { cour.Contour.Append(cour.Contour[0]).ToArray() }; }
            return new List<Vector2[]> { CiteDeMontagne.Cerne(l.Ou) };
        }

        // Tourne la vue vers ces traits et recule assez pour les voir tous, au milieu de ce que les panneaux laissent de l'écran. Ce qui se regarde de face se regarde aussi de plus haut, par-dessus les toits
        // de l'autre côté de la rue.
        public void Cadrer(List<Vector2[]> traits, float? face = null)
        {
            Vector2 bas = traits[0][0], haut = bas; foreach (var trait in traits) foreach (var p in trait) { bas = Vector2.Min(bas, p); haut = Vector2.Max(haut, p); }
            float loin = (haut - bas).magnitude * 1.05f + 40, gauche = Volet.Montree != null ? Volet.X + Volet.LARGEUR : Volet.LARGEUR_DU_RAIL, droite = Affaires.Cadre.gameObject.activeSelf ? ListeDesAffaires.LARGEUR + ListeDesAffaires.X : 0;
            float ecart = (gauche - droite) / Ecran.Cadre.rect.width * loin * Mathf.Tan(CameraDeLaCite.CHAMP * Mathf.Deg2Rad / 2) * decor.vue.aspect; Vector2 m = (bas + haut) / 2; float cap = face ?? camera.Cap; camera.Aller(new Vector3(m.x, 0, m.y) + Quaternion.Euler(0, cap, 0) * Vector3.left * ecart, cap, face.HasValue ? 54 : 38, loin);
        }

        // Une terre du pays : la page de la ville si c'est la sienne ; toute autre se montre sur la carte.
        void Garder(long cellule) { if (cellule == cite.cellule) { Volet.Ouvrir(PagesDeLaVille.VILLE); return; } CabinetDeCarte.Destination = cellule; Revenir(); }
        void MenerAuChantier(ChantierDuRegistre c)
        {
            if (Plan == null || c.CellId != cite.cellule) { Garder(c.CellId); return; } var ici = cite.Etat.Chantiers.Find(x => c.Cle == c.CellId + ":" + x.Identifiant); if (ici != null) Mener(ici.Ouvrage, ici.Lot); else Volet.Ouvrir(PagesDeLaVille.TRAVAUX);
        }
        // L'ennemi devant la ville, vu de derrière son camp : ses tentes d'abord, puis les murs qu'il bat. Rend faux tant que ce camp n'est pas dressé.
        bool MontrerLeCamp()
        {
            if (cite.Siege == null || cite.Etat.Siege == null) return false; if (EstUnChoix(Volet.Montree)) Volet.Fermer(); suivie = null; if (camera.Marche) camera.Basculer();
            Vector2 camp = cite.Siege.Plan.Camp, vers = ((Vector2)cite.PanDeVille(cite.Etat.Siege.Camp).Milieu - camp).normalized, vise = camp + vers * DEVANT_LE_CAMP; camera.Aller(new Vector3(vise.x, 0, vise.y), Mathf.Atan2(vers.x, vers.y) * Mathf.Rad2Deg, PLONGEE_SUR_LE_CAMP, RECUL_DU_CAMP); return true;
        }
        // Une alerte de cette ville y mène : là où le feu a pris, d'où la fièvre est partie, au chantier arrêté, au grain, au camp de l'ennemi. Rend faux pour les autres.
        bool Repondre(AlerteLue a, CasDAlerte c)
        {
            if (Plan == null || c.CellId != cite.cellule) return false;
            switch (a.Sorte)
            {
                case "incendie": case "fievre": { string sorte = a.Sorte == "incendie" ? ClientQuartiers.FEU : ClientQuartiers.FIEVRE; var avis = cite.Etat.Avis.Where(x => x.Sorte == sorte).OrderBy(x => Math.Abs(x.Tick - (c.Depuis ?? x.Tick))).FirstOrDefault(); if (avis == null) return false; if (EstUnChoix(Volet.Montree)) Volet.Fermer(); Montrer(cite.Contours(avis), cite.Face(avis)); return true; }
                case "chantier": { var arrete = cite.Etat.Chantiers.Find(x => c.Lot != null ? x.Lot == c.Lot : x.Arret != null); if (arrete == null) return false; Mener(arrete.Ouvrage, arrete.Lot); return true; }
                case "famine": case "vivres": case "reserve": Volet.Ouvrir(PagesDeLaVille.GRAIN); return true;
                case "siege": return MontrerLeCamp();
                default: return false;
            }
        }
        // Quitte la ville pour la carte ; plus rien ne règle alors le temps.
        public void Revenir() => retour = true;

        // --- Le clavier ------------------------------------------------------------------------------------------------------------------------------

        void Ecouter(Keyboard k)
        {
            if (k == null || EcranDuPays.Saisie || k.altKey.isPressed) return; if (k.escapeKey.wasPressedThisFrame) { Reculer(); return; } if ((k.enterKey.wasPressedThisFrame || k.numpadEnterKey.wasPressedThisFrame) && !EcranDuPays.CommandeChoisie) Ecran.Fenetre.Valider(); if (k.cKey.wasPressedThisFrame) Revenir(); if (Plan == null) return;
            TouchesDuTemps.Ecouter(k, horloge); for (int i = 0; i < duPays.Count; i++) if (k[Key.F1 + i].wasPressedThisFrame) Volet.Basculer(duPays[i].Nom); foreach (var page in Pages.Pages) if (int.TryParse(page.Touche, out int n) && k[Key.Digit1 + n - 1].wasPressedThisFrame) Volet.Basculer(page.Nom);
            if (k.bKey.wasPressedThisFrame) Construire(); if (k.vKey.wasPressedThisFrame) Regarder();
        }
        // Échap ferme ce qui est devant, une chose à la fois ; quand il ne reste rien, le menu s'ouvre.
        public void Reculer() { if (Ecran.Reculer()) return; if (Etat.Jugee != null) { Juger(null); return; } if (EstUnChoix(Volet.Montree)) { Relacher(); return; } if (Volet.Montree != null) { Volet.Fermer(); return; } if (camera.Marche) { camera.Basculer(); return; } Ecran.Menu.Ouvrir(); }
    }
}
