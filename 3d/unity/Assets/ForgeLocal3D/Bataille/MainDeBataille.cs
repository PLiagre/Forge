using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;

namespace Forge.Bataille
{
    // La main du joueur sur le champ : ce qu'elle montre, ce qu'elle choisit, ce qu'elle ordonne. Elle ne déplace personne et ne juge rien : elle écrit des ordres, et le monde
    // les joue ou les refuse. À gauche, on choisit ; à droite, on ordonne : un clic envoie, un ennemi visé s'attaque, un trait tiré range la ligne.
    public sealed class MainDeBataille : MonoBehaviour
    {
        const float SEUIL = 7, DEUX_CLICS = 0.32f, AUTOUR = 1.6f, HAUT = 2.1f, HAUT_A_CHEVAL = 2.7f;   // ce que la souris bouge avant de tirer un trait, en pixels ; ce qui se vise autour d'une troupe, en mètres
        static readonly float OUVERTURE = math.acos(0.7f);                                           // de part et d'autre de sa face, ce qu'une troupe de tireurs bat

        public ArmeesDeBataille Armees { get; private set; } public CameraDeBataille Oeil { get; private set; } public Marques Marques { get; private set; }
        public Func<bool> Mene = () => false;                                       // le joueur donne-t-il les ordres en ce moment
        public Func<int, OrdreDeTroupe> EnCours = _ => null;                        // l'ordre qu'une troupe suit
        public Action<List<OrdreDeTroupe>, string> Donner = (_, __) => { };         // des ordres, et ce qu'ils font en un mot
        public Action<string> Dire = _ => { };                                      // pourquoi rien n'est parti
        public bool automatique;                                                    // menée par une capture : ni clavier ni souris
        public int Camp { get; private set; } = -1;                                 // celui du joueur ; −1, il n'en a pas
        public IReadOnlyList<int> Choisies => choisies; public int Survolee { get; private set; } = -1;
        public int Designee = -1;                                                   // celle que montre une pièce de l'écran sous la souris ; −1, aucune
        public string Attente { get; private set; }                                 // l'ordre qui attend qu'on lui montre sa cible
        public MainSurLaPlace Murs { get; private set; }                            // ce qu'on fait des murs et des portes ; nul en rase campagne
        public OuvrageVise Vise { get; private set; }                               // le pan ou la porte sous la souris
        public OuvrageVise Montre;                                                  // celui que montre une pièce de l'écran sous la souris
        public float2? Lieu;                                                        // l'endroit dont parle cette pièce : un ouvrage, la grand-place
        public Rect? Cadre { get; private set; }                                    // le rectangle qu'on tire, en pixels
        public event Action Change = () => { };                                     // le choix a changé

        readonly List<int> choisies = new List<int>(); readonly List<int>[] groupes = Enumerable.Range(0, 10).Select(_ => new List<int>()).ToArray(); Vector2 pose; float2 trace; bool aGauche, aDroite, tire; int dernierClic = -1; float quandClic; List<Rendezvous> apercu; Color or, ivoire, rouge; Plane[] plans = new Plane[6];

        public void Prendre(ArmeesDeBataille armees, CameraDeBataille oeil, Marques marques, int camp)
        {
            Armees = armees; Oeil = oeil; Marques = marques; Camp = camp; choisies.Clear(); foreach (var g in groupes) g.Clear(); Attente = null; Survolee = -1; Vise = Montre = default; Lieu = null; oeil.designe = MontreParLEcran; Murs = armees.Scene.Assaut != null ? new MainSurLaPlace(armees.Scene.Assaut.Place, armees.Film, camp >= 0 && armees.Bataille.Camps[camp].Assaillant) : null; or = SocleInterface.Couleur("or-clair"); ivoire = SocleInterface.Couleur("titre"); rouge = Color.Lerp(SocleInterface.Couleur("braise"), Color.red, 0.55f); Change();
        }

        // ---------- Les troupes ----------

        BatailleLue Bataille => Armees.Bataille; Film Film => Armees.Film;
        EtatDeTroupe Derniere(int i) => Film.Pas(Film.Dernier).Troupes[i];
        public bool ALui(int i) => Bataille.Troupes[i].Camp == Camp;
        // Elle est encore sur le champ, telle qu'on la voit.
        public bool Presente(int i) { var v = Armees.Scene.Vues[i]; return v.hommes > 0 && v.attitude != Attitude.Partie && v.attitude != Attitude.Retiree; }
        // Elle écoute encore : le dernier pas que le monde a joué ne la dit ni en fuite, ni partie.
        public bool Ecoute(int i) { var e = Derniere(i); return ALui(i) && e.Hommes > 0 && e.Attitude != Attitude.Deroute && e.Attitude != Attitude.Partie && e.Attitude != Attitude.Retiree; }
        public TroupeEnMain EnMain(int i)
        {
            var t = Bataille.Troupes[i]; var v = Armees.Scene.Vues[i]; return new TroupeEnMain { troupe = i, hommes = math.max(1, v.hommes), arme = t.Arme, centre = v.centre, face = v.face, front = math.max(t.Espacement, v.front), profondeur = v.profondeur, espacement = t.Espacement, ecart = t.EcartDesRangs };
        }
        List<TroupeEnMain> Prises() => choisies.Where(Ecoute).Select(EnMain).ToList();

        // ---------- Choisir ----------

        public void Choisir(IEnumerable<int> troupes, bool ajouter = false)
        {
            var neuves = troupes.Where(i => ALui(i) && Presente(i)).Distinct().ToList(); var avant = choisies.ToList(); if (!ajouter) choisies.Clear();
            // Reprendre ce qui est déjà tenu le lâche.
            if (ajouter && neuves.Count > 0 && neuves.All(choisies.Contains)) choisies.RemoveAll(neuves.Contains); else foreach (int i in neuves) if (!choisies.Contains(i)) choisies.Add(i);
            choisies.Sort(); if (choisies.Count == 0) Attente = null; if (!avant.SequenceEqual(choisies)) Change();
        }
        public void ToutPrendre() => Choisir(Enumerable.Range(0, Bataille.Troupes.Length));
        public void Lacher() => Choisir(new int[0]);
        void MemeArme(int i) => Choisir(Enumerable.Range(0, Bataille.Troupes.Length).Where(j => Bataille.Troupes[j].Arme == Bataille.Troupes[i].Arme));
        public void Grouper(int n) { groupes[n].Clear(); groupes[n].AddRange(choisies); Change(); }
        public void Rappeler(int n) { if (groupes[n].Count > 0) Choisir(groupes[n].ToList()); }
        public int GroupeDe(int i) => Array.FindIndex(groupes, g => g.Contains(i));

        // Un clic sur une troupe, sur le champ, sur sa carte ou sur son enseigne : la prendre, ou l'attaquer.
        public void Cliquer(int troupe, bool droit, bool ajouter = false)
        {
            if (troupe < 0) return; if (droit) { if (!ALui(troupe)) Attaquer(troupe, ajouter); return; }
            if (Attente != null && !ALui(troupe)) { Attaquer(troupe, true); return; }
            bool deux = dernierClic == troupe && Time.unscaledTime - quandClic < DEUX_CLICS; dernierClic = troupe; quandClic = Time.unscaledTime; if (deux && ALui(troupe)) MemeArme(troupe); else if (ALui(troupe)) Choisir(new[] { troupe }, ajouter);
        }

        // La troupe que montre ce point de l'écran : la première boîte d'hommes que le regard traverse. −1, aucune.
        public int SousLaSouris(Vector2 ecran)
        {
            var rayon = Oeil.GetComponent<Camera>().ScreenPointToRay(ecran); int trouvee = -1; float pres = 1e9f;
            // Dans une ville, une maison ou un mur cache ce qui est derrière lui, et une troupe est où sont ses hommes : pressés dans une brèche, étirés dans une rue, en deux rangs sur un mur.
            if (Murs != null) { int h = Armees.Hommes.Sous(rayon.origin, rayon.direction, Oeil.sol, Presente, Oeil.SousLaSouris(ecran, out var mur) ? Vector3.Distance(rayon.origin, mur) + 3 : pres); return h < 0 ? -1 : Armees.Hommes.Tous[h].troupe; }
            for (int i = 0; i < Bataille.Troupes.Length; i++)
            {
                if (!Presente(i)) continue; var v = Armees.Scene.Vues[i]; float2 droite = Rangs.Droite(v.face); float haut = Bataille.Troupes[i].Arme == ArmeDeTroupe.Cavaliers ? HAUT_A_CHEVAL : HAUT, x = v.front / 2 + AUTOUR, z = v.profondeur / 2 + AUTOUR;
                // Le sol sous elle, de son plus bas à son plus haut : sur une pente, sa boîte est plus haute.
                float bas = 1e9f, sommet = -1e9f; for (int c = 0; c < 5; c++) { float2 p = c == 4 ? v.centre : v.centre + droite * (c % 2 == 0 ? -x : x) + v.face * (c < 2 ? -z : z); float h = Oeil.sol(p.x, p.y); bas = math.min(bas, h); sommet = math.max(sommet, h); } sommet += haut;
                float2 o = new float2(rayon.origin.x, rayon.origin.z) - v.centre, s = new float2(rayon.direction.x, rayon.direction.z); var origine = new float3(math.dot(o, droite), rayon.origin.y, math.dot(o, v.face)); var sens = new float3(math.dot(s, droite), rayon.direction.y, math.dot(s, v.face));
                float3 inverse = 1 / math.select(sens, 1e-6f, math.abs(sens) < 1e-6f), a = (new float3(-x, bas, -z) - origine) * inverse, b = (new float3(x, sommet, z) - origine) * inverse; float entre = math.cmax(math.min(a, b)), sort = math.cmin(math.max(a, b)); if (sort < math.max(entre, 0) || entre >= pres) continue; pres = entre; trouvee = i;
            }
            return trouvee;
        }
        // Où est cette troupe telle qu'on la voit.
        float2 Ou(int i) => Murs != null && Armees.Hommes.Debout(i) > 0 ? Armees.Hommes.Milieu(i) : Armees.Scene.Vues[i].centre;

        // Les siennes dont un homme au moins est dans ce rectangle de l'écran.
        List<int> Dans(Rect r)
        {
            var camera = Oeil.GetComponent<Camera>(); var sortie = new List<int>(); var tous = Armees.Hommes.Tous; for (int i = 0; i < Bataille.Troupes.Length; i++) { if (!ALui(i) || !Presente(i)) continue; int n = Armees.Hommes.Debout(i), pas_ = math.max(1, n / 40); for (int p = 0; p < n; p += pas_) { var h = tous[Armees.Hommes.Homme(i, p)]; var e = camera.WorldToScreenPoint(new Vector3(h.ou.x, Oeil.sol(h.ou.x, h.ou.y) + h.hauteur + 1, h.ou.y)); if (e.z > 0 && r.Contains(new Vector2(e.x, e.y))) { sortie.Add(i); break; } } } return sortie;
        }

        // ---------- Ordonner ----------

        bool Peut(out List<TroupeEnMain> prises)
        {
            prises = Prises(); if (Camp < 0 || Film.Issue != null) return false; if (choisies.Count == 0) return false; if (!Mene()) { Dire("Votre capitaine mène la bataille."); return false; } if (prises.Count == 0) { Dire("Ces troupes n'écoutent plus."); return false; } return true;
        }
        List<Rendezvous> Deplacer(List<TroupeEnMain> t, float2 but) => Murs != null && Murs.Dedans(but) ? Murs.Deplacer(t, but) : Ordonnance.Deplacer(t, but);
        public void Aller(float2 but) { if (Peut(out var t)) Donner(Ordonnance.Aller(Deplacer(t, but), Demi), "En marche"); }
        // Un mur se garnit ou s'escalade, une porte se tient ou s'enfonce, une brèche se passe.
        public void Ordonner(OuvrageVise v) { if (Murs == null || v.Rien || !Peut(out var t)) return; Attente = null; Donner(Murs.Ordonner(t, v), Murs.Geste(v).dit); Change(); }
        // L'ouvrage où se tient cette troupe, quand elle est sur un mur.
        OuvrageVise SousElle(int i) { var v = Armees.Scene.Vues[i]; return Murs != null && v.lieu == LieuDeTroupe.Mur && v.pan >= 0 ? OuvrageVise.Pan(v.pan) : default; }
        // Le mur où un clic droit sur elle enverrait celles qu'on tient : le rejoindre quand elle est des nôtres, l'escalader quand elle le défend.
        OuvrageVise ParElle(int i) => Murs == null || choisies.Count == 0 || choisies.Contains(i) || !ALui(i) && !Murs.Assaille ? default : SousElle(i);
        public void Ranger(float2 a, float2 b) { if (Peut(out var t)) Donner(Ordonnance.Aller(Ordonnance.Aligner(t, a, b), Demi), "En ligne"); }
        // `melee` : même les tireurs vont au contact.
        public void Attaquer(int cible, bool melee = false)
        {
            if (!Peut(out var t)) return; Attente = null; var tirent = t.Where(x => !melee && x.arme == ArmeDeTroupe.Tireurs && Derniere(x.troupe).Traits > 0).ToList(); var chargent = t.Where(x => !tirent.Any(y => y.troupe == x.troupe)).ToList(); var ordres = Ordonnance.Tous(tirent, OrdreDeTroupe.TIRER);
            // Qui est sur un mur ne s'attaque, du dehors, que par ce mur.
            var mur = SousElle(cible); var dehors = mur.Rien || !Murs.Assaille ? new List<TroupeEnMain>() : chargent.Where(x => Derniere(x.troupe).Lieu == LieuDeTroupe.Dehors).ToList(); ordres.AddRange(Ordonnance.Tous(chargent.Where(x => !dehors.Any(y => y.troupe == x.troupe)), OrdreDeTroupe.CHARGER)); foreach (var o in ordres) o.Cible = cible; if (dehors.Count > 0) ordres.AddRange(Murs.Ordonner(dehors, mur));
            Donner(ordres, tirent.Count == t.Count ? "Tirez" : "À l'attaque");
        }
        public void Tenir() { if (Peut(out var t)) Donner(Ordonnance.Tous(t, OrdreDeTroupe.TENIR), "Halte"); }
        public void SeReplier() { if (Peut(out var t)) Donner(Ordonnance.Tous(t, OrdreDeTroupe.SE_REPLIER), "Repli"); }
        // Le prochain ennemi qu'on montrera sera chargé, même par des tireurs ; ou le prochain ouvrage, garni, escaladé, enfoncé.
        public void Viser(string ordre = OrdreDeTroupe.CHARGER) { if (Attente == ordre) Attente = null; else if (Peut(out _)) Attente = ordre; Change(); }
        float2 Demi => new float2(Bataille.Champ.Largeur, Bataille.Champ.Profondeur) / 2 - 2;

        // ---------- La souris et le clavier ----------

        public static bool SurLInterface => EventSystem.current != null && EventSystem.current.IsPointerOverGameObject();

        // Échap lâche ce qu'on tient. Rend faux quand il ne restait rien à lâcher.
        public bool Reculer() { if (Attente != null) { Attente = null; Change(); return true; } if (choisies.Count > 0) { Lacher(); return true; } return false; }

        void Update()
        {
            if (Armees?.Scene == null || Oeil == null) return; choisies.RemoveAll(i => !Presente(i)); if (!automatique) { Souris(); Clavier(); } Eclairer(); Tracer();
        }

        void Souris()
        {
            var s = Mouse.current; if (s == null) return; Vector2 ici = s.position.ReadValue(); bool dessus = SurLInterface, plusieurs = Keyboard.current != null && (Keyboard.current.shiftKey.isPressed || Keyboard.current.ctrlKey.isPressed);
            if (!aGauche && !aDroite) { bool champ = !dessus && Oeil.GetComponent<Camera>().pixelRect.Contains(ici); Survolee = dessus ? Designee : champ ? SousLaSouris(ici) : -1; Vise = dessus ? Montre : !champ ? default : Survolee < 0 ? Ouvrage(ici) : ParElle(Survolee); }
            if (s.leftButton.wasPressedThisFrame && !dessus && !aDroite) { aGauche = true; pose = ici; }
            if (aGauche)
            {
                Cadre = Vector2.Distance(pose, ici) > SEUIL ? Rect.MinMaxRect(math.min(pose.x, ici.x), math.min(pose.y, ici.y), math.max(pose.x, ici.x), math.max(pose.y, ici.y)) : (Rect?)null;
                if (!s.leftButton.isPressed) { aGauche = false; if (Cadre is Rect r) Choisir(Dans(r), plusieurs); else { int t = SousLaSouris(ici); var v = t < 0 ? Ouvrage(ici) : ALui(t) ? default : SousElle(t); if (Attente != null && Attente != OrdreDeTroupe.CHARGER) { if (!v.Rien) Ordonner(v); } else if (t >= 0 && (ALui(t) || Attente != null)) Cliquer(t, false, plusieurs); else if (!plusieurs) Lacher(); } Cadre = null; }
            }
            // À droite : un clic sur un ennemi l'attaque ; ailleurs on va, ou l'on se range sur le trait qu'on a tiré.
            if (s.rightButton.wasPressedThisFrame && !dessus && !aGauche && choisies.Count > 0) { int t = SousLaSouris(ici); var v = t < 0 ? Ouvrage(ici) : SousElle(t); if (t >= 0 && !ALui(t)) Attaquer(t, plusieurs); else if (!v.Rien) Ordonner(v); else if (Oeil.SousLaSouris(ici, out var p)) { aDroite = true; tire = false; pose = ici; trace = new float2(p.x, p.z); } }
            if (aDroite)
            {
                float2 bout = Oeil.SousLaSouris(ici, out var p) ? new float2(p.x, p.z) : trace; tire |= Vector2.Distance(pose, ici) > SEUIL; bool ligne = tire && math.distance(bout, trace) > Ordonnance.TROP_COURT; var prises = Prises(); apercu = ligne ? Ordonnance.Aligner(prises, trace, bout) : Deplacer(prises, trace);
                if (!s.rightButton.isPressed) { aDroite = false; apercu = null; if (ligne) Ranger(trace, bout); else Aller(trace); }
            }
        }

        // Le pan ou la porte que montre ce point de l'écran.
        public OuvrageVise Ouvrage(Vector2 ecran) => Murs != null && Oeil.SousLaSouris(ecran, out var p) ? Murs.Sous(p) : default;

        void Clavier()
        {
            var k = Keyboard.current; if (k == null || EcranDuPays.Saisie || k.altKey.isPressed) return; bool ctrl = k.ctrlKey.isPressed; if (ctrl && k.FindKeyOnCurrentKeyboardLayout("a")?.wasPressedThisFrame == true) ToutPrendre(); if (k.backspaceKey.wasPressedThisFrame) Tenir(); if (k.fKey.wasPressedThisFrame && choisies.Count > 0) Rejoindre();
            for (int n = 0; n < 10; n++) if (k[Key.Digit1 + n].wasPressedThisFrame) { if (ctrl) Grouper(n); else Rappeler(n); }
        }
        // Où est, sur le champ, ce dont la souris touche l'étiquette, la carte ou le signe.
        Vector2? MontreParLEcran() { var c = Designee >= 0 && Presente(Designee) ? Ou(Designee) : Lieu; return c is float2 p ? new Vector2(p.x, p.y) : (Vector2?)null; }
        // La caméra va aux troupes choisies.
        public void Rejoindre() { if (choisies.Count == 0) return; float2 m = 0; foreach (int i in choisies) m += Ou(i); m /= choisies.Count; Oeil.Montrer(new Vector2(m.x, m.y), math.min(Oeil.Distance, 90)); }

        // ---------- Ce qui se voit ----------

        void Eclairer() { for (int i = 0; i < Bataille.Troupes.Length; i++) Armees.Eclairer(i, choisies.Contains(i) ? 0.75f : i == Survolee ? 0.55f : 0); }

        void Tracer()
        {
            Marques.Effacer(); GeometryUtility.CalculateFrustumPlanes(Oeil.GetComponent<Camera>(), plans);
            foreach (int i in choisies) { SousLesPieds(i, or, 0.9f); Suivre(i, 1); if (choisies.Count <= 6) Portee(i, or, 0.6f); }
            if (Survolee >= 0 && !choisies.Contains(Survolee) && Presente(Survolee)) { bool ami = ALui(Survolee); SousLesPieds(Survolee, ami ? ivoire : rouge, 0.6f); Suivre(Survolee, 0.6f); Portee(Survolee, ami ? ivoire : rouge, 0.6f); }
            if (Murs != null && !Vise.Rien) Murs.Souligner(Marques, Vise, choisies.Count > 0 ? or : ivoire, 1);
            if (apercu != null) foreach (var r in apercu) Montrer(r, or, 1, true); Marques.Envoyer();
        }

        // Un cercle sous chacun de ses hommes.
        void SousLesPieds(int i, Color c, float part)
        {
            var v = Armees.Scene.Vues[i]; float2 ici = Ou(i); float large = math.length(new float2(v.front, v.profondeur)) + (Murs != null ? 40 : 12); if (!GeometryUtility.TestPlanesAABB(plans, new Bounds(new Vector3(ici.x, Oeil.sol(ici.x, ici.y), ici.y), new Vector3(large, 60, large)))) return;
            var tous = Armees.Hommes.Tous; int n = Armees.Hommes.Debout(i); bool monte = Bataille.Troupes[i].Arme == ArmeDeTroupe.Cavaliers; for (int p = 0; p < n; p++) { var h = tous[Armees.Hommes.Homme(i, p)]; Marques.Rond(h.ou, monte ? 0.85f : 0.42f, c, part, true, h.hauteur); }
        }

        // L'ordre qu'elle suit : où elle va et comment elle s'y rangera, ou l'ennemi qu'elle vise.
        void Suivre(int i, float part)
        {
            var o = Ecoute(i) ? EnCours(i) : null; if (o == null) return; var v = Armees.Scene.Vues[i]; v.centre = Ou(i); if (Murs != null && Vers(o) is OuvrageVise ouvrage) { SuivreAuMur(v, ouvrage, part); return; }
            if (o.Ordre == OrdreDeTroupe.AVANCER && o.Vers is Vector2 vers)
            {
                float2 but = vers; float loin = math.distance(but, v.centre); if (loin < 3) return; float2 face = o.Face is Vector2 f ? math.normalizesafe((float2)f, v.face) : math.normalizesafe(but - v.centre, v.face); var t = EnMain(i); float front = o.Front ?? v.front; int files = math.clamp((int)(front / t.espacement + 0.5f), 1, t.hommes);
                Montrer(new Rendezvous { troupe = i, centre = but, face = face, front = front, profondeur = Rangs.Nombre(t.hommes, files) * t.ecart }, or, 0.85f * part, true); float2 sens = (but - v.centre) / loin; float depart = v.profondeur / 2 + 2, arrivee = 4; if (loin > depart + arrivee + 6) Marques.Fleche(v.centre + sens * depart, but - sens * arrivee, or, 0.9f * part);
            }
            else if ((o.Ordre == OrdreDeTroupe.CHARGER || o.Ordre == OrdreDeTroupe.TIRER) && o.Cible is int cible && cible >= 0 && cible < Bataille.Troupes.Length && Presente(cible) && v.attitude != Attitude.Melee) { float2 but = Ou(cible), sens = math.normalizesafe(but - v.centre, v.face); if (math.distance(but, v.centre) > 24) Marques.Fleche(v.centre + sens * 6, but - sens * 6, rouge, 0.95f * part); }
        }

        // L'ouvrage qu'un ordre lui donne à prendre ou à tenir.
        static OuvrageVise? Vers(OrdreDeTroupe o) => !(o.Cible is int rang) || rang < 0 ? (OuvrageVise?)null : o.Ordre == OrdreDeTroupe.GARNIR || o.Ordre == OrdreDeTroupe.ESCALADER ? OuvrageVise.Pan(rang) : o.Ordre == OrdreDeTroupe.ENFONCER ? OuvrageVise.Porte(rang) : (OuvrageVise?)null;
        void SuivreAuMur(TroupeAuFilm v, OuvrageVise ouvrage, float part)
        {
            var c = Murs.Assaille ? rouge : or; if (ouvrage.EstUnPan && Murs.Place.Pans[ouvrage.Rang] == null || ouvrage.EstUnePorte && Murs.Place.Portes[ouvrage.Rang] == null) return; Murs.Souligner(Marques, ouvrage, c, 0.8f * part); if (v.pan == ouvrage.Rang && ouvrage.EstUnPan) return;
            float2 but = Murs.Assaille ? Murs.Devant(ouvrage) : Murs.Derriere(ouvrage), sens = math.normalizesafe(but - v.centre, v.face); if (math.distance(but, v.centre) > 24) Marques.Fleche(v.centre + sens * 6, but - sens * 2, c, 0.9f * part);
        }

        // La place où une troupe ira, et une pastille par homme : ce qu'on relâche est ce qu'on aura.
        void Montrer(Rendezvous r, Color c, float part, bool hommes)
        {
            Marques.Place(r.centre, r.face, r.front, r.profondeur, c, part); if (!hommes) return; var t = EnMain(r.troupe); int files = math.clamp((int)(r.front / t.espacement + 0.5f), 1, t.hommes); bool monte = t.arme == ArmeDeTroupe.Cavaliers; for (int p = 0; p < t.hommes; p++) Marques.Rond(Rangs.AuMonde(Rangs.Place(p, t.hommes, files, t.espacement, t.ecart), r.centre, r.face), monte ? 0.5f : 0.26f, c, part, false);
        }

        // Jusqu'où portent des tireurs qui ont encore des traits.
        void Portee(int i, Color c, float part) { var t = Bataille.Troupes[i]; if (t.Portee > 0 && Derniere(i).Traits > 0) Marques.Arc(Ou(i), Armees.Scene.Vues[i].face, t.Portee, OUVERTURE, c, part); }

        void OnDisable() { if (Marques != null) { Marques.Effacer(); Marques.Envoyer(); } }
    }
}
