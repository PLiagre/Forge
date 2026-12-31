using System.Runtime.InteropServices;
using Forge.Montagne;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;
using Random = Unity.Mathematics.Random;

namespace Forge.Bataille
{
    // Les carreaux et les flèches. Chacun part d'une main, suit sa courbe et se fiche en terre ; le shader le place d'après l'heure, rien ne
    // le déplace ici. Ils sont pour l'œil : qui est touché, le monde l'a déjà dit. Les plus vieux cèdent la place aux nouveaux.
    public sealed class Traits : DessinSansObjet
    {
        [StructLayout(LayoutKind.Sequential)] struct Trait { public float4 depart, vitesse, sorte; } // d'où il part et quand ; sa vitesse et la durée de son vol ; sa longueur, s'il se perd dans un corps, un hasard
        const int TOUS = 24576; const float PESANTEUR = 9.81f, DEDANS = 0.66f; // la part des traits qui frappent un homme ou se brisent, et qu'on ne voit pas fichés en terre
        static readonly int LISTE = Shader.PropertyToID("_Traits"), INSTANT = Shader.PropertyToID("_InstantDesTraits");

        Material materiau; GraphicsBuffer tampon; MaterialPropertyBlock bloc; readonly Trait[] liste = new Trait[TOUS]; int suivant, premierNeuf, neufs, nombre; Random alea = new Random(77); float instant;
        public int Partis { get; private set; }

        public void Preparer(Shader shader) { Rendre(); materiau = Matiere(shader, "Traits"); tampon = new GraphicsBuffer(GraphicsBuffer.Target.Structured, TOUS, Marshal.SizeOf<Trait>()); bloc = new MaterialPropertyBlock(); suivant = neufs = nombre = premierNeuf = Partis = 0; }

        // Tire de `main` vers `but`, à l'instant `quand` de la bataille. Une arbalète tire plus tendu et plus vite qu'un arc.
        public void Tirer(float3 main, float3 but, double quand, bool arbalete)
        {
            float2 plan = but.xz - main.xz; float loin = math.length(plan); if (loin < 3) return; float monte = but.y - main.y, vite = (arbalete ? 52 : 43) * alea.NextFloat(0.94f, 1.06f);
            // Le plus tendu des deux angles qui portent là ; trop loin, on tire plus fort plutôt que de tomber court.
            float v2 = vite * vite, sous; while ((sous = v2 * v2 - PESANTEUR * (PESANTEUR * loin * loin + 2 * monte * v2)) < 0) v2 *= 1.12f; float tan = (v2 - math.sqrt(sous)) / (PESANTEUR * loin); if (!arbalete && loin > 90) tan = math.max(tan, 0.42f);
            vite = math.sqrt(PESANTEUR * loin * loin * (1 + tan * tan) / (2 * math.max(0.05f, loin * tan - monte))); float cos = 1 / math.sqrt(1 + tan * tan); float2 sens = plan / loin;
            liste[suivant] = new Trait { depart = new float4(main, (float)quand), vitesse = new float4(sens.x * vite * cos, vite * cos * tan, sens.y * vite * cos, loin / (vite * cos)), sorte = new float4(arbalete ? 0.42f : 0.76f, alea.NextFloat() < DEDANS ? 1 : 0, alea.NextFloat(), 0) };
            if (neufs == 0) premierNeuf = suivant; suivant = (suivant + 1) % TOUS; neufs = math.min(neufs + 1, TOUS); nombre = math.min(nombre + 1, TOUS); Partis++;
        }

        // L'heure de la bataille : les traits suivent sa vitesse et s'arrêtent avec elle.
        public void Heure(double temps) => instant = (float)temps;
        public void Oublier() { suivant = neufs = nombre = premierNeuf = 0; }

        protected override void Dessiner(Camera camera)
        {
            if (nombre == 0 || materiau == null) return;
            if (neufs > 0) { int bout = math.min(neufs, TOUS - premierNeuf); tampon.SetData(liste, premierNeuf, premierNeuf, bout); if (bout < neufs) tampon.SetData(liste, 0, 0, neufs - bout); neufs = 0; }
            bloc.SetBuffer(LISTE, tampon); bloc.SetFloat(INSTANT, instant); Graphics.RenderPrimitives(new RenderParams(materiau) { worldBounds = PARTOUT, matProps = bloc, camera = camera, shadowCastingMode = ShadowCastingMode.Off, receiveShadows = false, layer = gameObject.layer }, MeshTopology.Triangles, 18, nombre);
        }
        void Rendre() { tampon?.Dispose(); tampon = null; if (materiau != null) Destroy(materiau); }
        void OnDestroy() => Rendre();
    }
}
