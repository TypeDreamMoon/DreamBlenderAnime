"""Offline, user-local, additive installer for the Dream bundle."""
from pathlib import Path
import argparse, os, shutil, hashlib, tempfile
ROOT=Path(__file__).resolve().parent
# Only these audited texture-free, action-free models belong in the suite.
BASE_ASSETS = {
    "skills/dream-blender-anime-body/assets/Rin_Body.blend": "8a47eb6ab0646c1f86e03349814c5f93d73717e37af41d7700f5084127ef838f",
    "skills/dream-blender-anime-head/assets/Rin_Face.blend": "a070972c2f6ddec16f2033c68e36f5c4aee6745fe23ee02b136c4e718fabc1f1",
}


def read_base(name, root):
    path = root / name
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root):
        raise ValueError("missing or linked reference model: " + name)
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != BASE_ASSETS[name]:
        raise ValueError("reference model differs from the approved asset: " + name)
    return raw


def files(path):
    return {p.relative_to(path):hashlib.sha256(p.read_bytes()).digest()
            for p in path.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}

# V1 fingerprints cover names and content, normalizing line endings only.
V1 = {
  "dream-blender-anime-accessories": "1e56579e0f62fbb9823cc696f46e8ead2494cdaf8f838b6542cbf62d44b74a76",
  "dream-blender-anime-body": "1e1248ce6ec08a03d4301164f19308a2fabb1befda1c417c380027b023a88eb8",
  "dream-blender-anime-character": "ff714ca4feceebed0020f93ab87beeecceec51ae0072da18a69a4e897e79447d",
  "dream-blender-anime-clothing": "d4fe59e974de7bdc078e38a1d4171149d2113b6e045a93f0f5587f03706bf524",
  "dream-blender-anime-delivery": "ebb2365c3887daaf0fa8db28bc0edfcc7c3329793195c488c567336e000cbcad",
  "dream-blender-anime-geometry": "e88181a0e3d598008fc14076e09c239b5c46c6fb18a4d3d3c80898e3abf4ee33",
  "dream-blender-anime-hair": "9c991021157e178d6a0a418b269dc694134e9f3afef1e30c30e61592e80e3568",
  "dream-blender-anime-head": "a7609bb136e5122fb86424e99430be31d9c838a53bf15f6344496339e7427937",
  "dream-blender-anime-material": "dd2cff5b3d4759704d36b38768b4d3f34529f6609e438cba0862832fb8acb685",
  "dream-blender-anime-reference": "49110e7a1680bf116a2570d138ad6034d31f7e13e4973436ffe2db19ca460042",
  "dream-blender-anime-review": "d4a55bfad42086581a5c23b0011d33d61b385ed94119e19624977a0f41225363",
  "dream-blender-anime-rig": "0076b71abbaced75a5d22a2734f462bd502d4a5eaeb43f5619cba58b6d01b6a4",
  "dream-blender-anime-ue": "f5539a2f07feaa94b270cd5dbfe00f308ee0947c28d0b3fab5c5d1a3577c1d07",
  "dream-blender-anime-uv": "744e0d50c47f15cde266d06392e54458499a85c5eed9355e04865e3e23d8b877"
}
PREVIOUS = {'dream-blender-anime-character': 'dc95c5bd0cbaa0a950e6c45de864f4c88117bd39b51a615696c46aecb064a13b'}
PREVIOUS_PATCH = {'dream-blender-anime-character': 'a2575739a416336dc7dea35691a5becf6913a952e4d92e6dc4100cdec328fba7'}
V202 = {
    "dream-blender-anime-character": "b6cda2fb133e7027dd2ed7a2233140e3ca28b448146fc7a3fbac84559f3808bc",
    "dream-blender-anime-geometry": "b7f47fcf0bb91fc72b6385e739fe97b4484a9cae7bf508b47f9d19316ff2c771",
    "dream-blender-anime-hair": "a980e348f362ae0c426ab40e63006392a3c390df7a04bbfaa93aea0ed1142fa7",
    "dream-blender-anime-head": "df24e2cb2050fc1a20f0b641d767a7539d6c2e9ae949867fe9c9c6dae3f1effc",
    "dream-blender-anime-review": "a86587aade473738d2b51e9b707328679bbf9218753ac7b7fba3550ae7d8d457",
    "dream-blender-anime-rig": "4f971c90499433ebc700c2eaca997493adb6a718cbef3fa251b47b5883da555f",
    "dream-blender-anime-ue": "53b453fc96504a19ecdfed537bd0e419cf5fdaae295425b0b833ecc4234a8006"
}

# Stock trees before the evaluated edge-chain audit.
FLOW_BASE = {
    "dream-blender-anime-character": "34f9da817a0d0db30ed808310f10e6e17874d4236fcd425f018fa38004577401",
    "dream-blender-anime-geometry": "5ae3c4284201dc756bf5527428f2815aacbbd06e3927679311badac1d7ba01ef",
    "dream-blender-anime-hair": "295d751696ea3dd8f94ccf903a438b4e22039ec9cef8d2bb5740d92bb46a36c0",
    "dream-blender-anime-weights": "c1a31a4a7a1d4cf10da58e2e0ba5fcdbfbd7a1260b0afc646cf28dce7678bb02"
}

# Additional unmodified skill trees from prior offline bundles.
BUNDLES = {
    # Card fitting edition, before the shared provider guide.
    "dream-blender-anime-hair": [
        "16e38fdf5ed13852aea799d5259f586fcf72c6bdf4b0b2f596a2e45c1c93470a",
    ],
    "dream-blender-anime-body": ["4388c1732b1afe1ec6c08db7fa5192b71eea1422081fec31f157058005644d40"],
    "dream-blender-anime-clothing": ["d0cd7072b9b1204d315f9cbc63f05ae4de130caebdc5538d18a68bced138413b"],
    "dream-blender-anime-review-loop": [
        "7f9d8480f76569c5c0dd3e4132157149ca9954b61047a81df4818559734e3ba6",
        "09db741ff1a51128af9970b8c618b3dc7b621efd42d007dba6578dc2e2b8eaad"
    ],
    "dream-blender-anime-animation": [
        "2ade5688bb3148f290bed8ffb285df4e343e429737db311b735978a76fe7ffa4"
    ],
    "dream-blender-anime-character": [
        "384dfaf03fc24911b993e9323b6fa9dbdfe1f25e83e3ec086574aecf37ee6e72",
        "5433170a9a9fb2c73791bdef216b4448c81855166cbd1907d96bad93c9fbe4bf",
        "6378596cd0380259526e7c765eba336d8284babb7ccd0578bdf9134f84f8fc74"
    ],
    "dream-blender-anime-correctives": [
        "f6410f596f906993da113510245a484a609b2bb07a173e00ec4fdd59f81f9bfe",
        "82ca4aa5d808f38765e9e389b3e2f0f8e237209c659d313692bf8b3f32e1a080"
    ],
    "dream-blender-anime-delivery": [
        "3b0005fe58e32669489706cda447f58bb6242f9f505bd7db03d1bee9bce5c0ac"
    ],
    "dream-blender-anime-expression": [
        "b3863450001ad0f3df622cc9ca56bbeb32b49ede09ef1b741f96c0f6204a7859",
        "7476633c8dc3454c2811e09aa576ee7c1f2ae4d27523fffe13f83d7d23e9f5ca"
    ],
    "dream-blender-anime-geometry": [
        "f09aa58e6e41d2aebd77bbaf35c6c0520a7a217442443ff72fa5150187bae796",
        "c68ce03c60b3124314d580684c366dc001470820a44ea0b21bc02477120719ce"
    ],
    "dream-blender-anime-head": [
        "a808f35d66660792e31edefb1bd7e449bbfbb69915c7f8147781961d62ec0a72",
        "0fee498bdc9e78ca8814b8033a9468ad181e0499d1d6b75dd06be11f175d996f"
    ],
    "dream-blender-anime-rig": [
        "d83b96453c55b29efc3c3ee48f63012a4a554cbaab6d480fd38aec5e1a195db6"
    ],
    "dream-blender-anime-ue": [
        "dd9ea32b1283b1f927a8394eb0d1021da667aec655a802f2d4e00aa9419b2115",
        "50bca9b38becc429da9c030b08d931edcd8366b5b43ad27493f0b0273447df07"
    ]
}

# Local suite before the evaluated wardrobe and game handoff checks.
WARDROBE_BASE = {
    "dream-blender-anime-character": "9e9961013643342ee27859d9fd02050d43a37b61dd9d0e2ec4749dbb2aadf33d",
    "dream-blender-anime-clothing": "625642f444d26aac9cfd82d65504beb7ed2e59206d6f00633c2b3943fbe73d2a",
    "dream-blender-anime-ue": "ddf9bf5d107e8ec8dbbd60f6c70764c8771ea36069083bbc8e4c6f5d23742779",
}

# Stock skill trees before pose-target solving.
POSE_BASE = {
    "dream-blender-anime-character": "37cf121119f68a9b8a59033f49c3e9af6023dc61235034ef87f75f1149f7d154",
    "dream-blender-anime-correctives": "49f7459ede3fdc7a86f097de913b547d988548d1f1ef4d4fe8494b10d6813f90",
    "dream-blender-anime-consistency": "d99c2daf15f57378c330ff5523dadbeb92338ffb04cb0ad40e9726e14bcffa96"
}

FLEX_BASE = {
    "dream-blender-anime-rig": "12f49298c429eae20e828879d41fb3886e713dfad03acd547518a4b510e397c5",
    "dream-blender-anime-correctives": "9ad88d5fd7f8469908e79e0dfa51912bfbcc58537229382f4d5c4acfc382c01c",
    "dream-blender-anime-weights": "afc1edd69df375559025414dcdbcbfa9bc3b6dd6b256754a6f2b02e0b8d5619e"
}

# Unmodified suite immediately before portable inputs and style adaptation.
PORTABLE_BASE = {
    "dream-blender-anime-animation": "fe1915552efc4242ee816b02b4cdbf1f44a493dde7606eab62604c852a9f804a",
    "dream-blender-anime-art-direction": "7604d5ce114e5bffbeac549248be5b829786eda286c52707bf00ed53de0c5203",
    "dream-blender-anime-brief": "adc45eaee74efa2661164fb44dfc4839632aa5d61688fa7324c120f526f43385",
    "dream-blender-anime-character": "e766966f3b27aad7e8bb61920762bb920011292dcf22e097c1e4cc2ee63729df",
    "dream-blender-anime-correctives": "f0d12cf8cd48758adda6d40001c30d5460babffd39dd02618506ad58d5842bf2",
    "dream-blender-anime-delivery": "222fd2f91dd4d01ed9c35341f7e4d2cd70f44bcbd3f95aab1130fcd0a125ac0b",
    "dream-blender-anime-expression": "47032d6521084a1279b0b9f0a1e7a9cf6aeb0510cbfb49db9fa8f56e66a8a6fc",
    "dream-blender-anime-hair": "0c6bbd627a2b7a2e54d658bb66d571eece74906e65e2873b735d4e43252fd5c8"
}

# Last portable suite before the optional topology bridge.
BEFORE_RETOPO = {
    "dream-blender-anime-body": "d67ced11350f0b7a7b1595d796a0a7ff4034c2b7fc406de91529d57270e02b5f",
    "dream-blender-anime-character": "680f46dfe98d5225a1684c12943e389668d04c6136421a6fd9c20bcee48a305d",
    "dream-blender-anime-geometry": "38c6f70c8af2e93ad6d35870ad2c1b5d123a71ab72f04b4ce30bcf13eb1ecef8",
}

PREVIOUS_REFERENCE = {
    "dream-blender-anime-body": "0b5fe37db8ca42ea9a4c187cedd3bea4623f369baccfc82fd42cd457be002d54",
    "dream-blender-anime-character": "6b77f6c945214b81163b38cbbd55d4c573752ef4f3129bc4d2a01eb58f01de68",
    "dream-blender-anime-hair": "3df7ab1b2e878fd9165ac41f03323450a5c7feaa53823df5cb7dca50908d5a20",
    "dream-blender-anime-head": "784b24f2b03b486e5e624af7b993e675954afa607e60645d1fd9a71116ca5516",
}

BEFORE_BASES = {
    "dream-blender-anime-body": "c5e3a21bbcfb935c7ee93d9a07872cf98f96000dc960aafb8345249f3fe85058",
    "dream-blender-anime-character": "6f8ea992be9504b45f1a0a8e77d75b849e5b709bbd0364b521667a23248dbbfc",
    "dream-blender-anime-head": "6c6c1d864a7a5df9f7c13fe8255737a02a91f99c7caa3ef27b68b327cf420b3d",
}

BEFORE_PRODUCTION = {
    "dream-blender-anime-body": "4c31b6bf0c21669b639e60b73932193e8f0503922d93f6bb7749eb74a0e1ae83",
    "dream-blender-anime-character": "23fe08ec96a3acc898c6636adf9d4c98a9517ff1d1f6485661fcca896b00bd54",
    "dream-blender-anime-delivery": "4f0a3188126b797bd85f70bc7b72147b6800bef3b68c6479c3f8c15798f7da81",
    "dream-blender-anime-hair": "b7e2472cc418b91340241458c41fa313cf67102c928681027e4c03beb1f7d761",
    "dream-blender-anime-head": "fc9814a96fa493ef9364b1b8e929e8b73c300b2f25457bbf34850f65d09fd154",
    "dream-blender-anime-planning": "e97d4ddc5180868e68492464eecb2533ee4e7f8b20246ad7353ba6b34dfffe3e",
    "dream-blender-anime-rig": "11ece9a1f4b9cdb61810cdb763e9b2d9f53a7eba99e8e0fed53632aa2ee198d0"
}

BEFORE_COMPARE = {
    "dream-blender-anime-art-direction": "5d44adf362ad0573f627f0ff27c94d0d3185f6c917899212be333cce7a0f9a34",
    "dream-blender-anime-body": "f26ddc6db558961dff0742fee8d303c8c69d7cfd059b0b09203bce4016f4fc83",
    "dream-blender-anime-character": "8f585451a6cf3408728f50071b7304b6ca3454499b256c1d46e8190249093848",
    "dream-blender-anime-clothing": "16dcc47b27b2307f3184e866e60fd6df3c12a09c0ee705e2d28568b4a8cd7b38",
    "dream-blender-anime-consistency": "c17a16c31d5e87e6926f3572efb01a86ec44eadef32d3dae270e85c396d79b8d",
    "dream-blender-anime-hair": "34a032e1104d4a2efa70c981913473fb493d0177cda3b73b60239d126d2e4c7c",
    "dream-blender-anime-head": "c6bf48d05464590d93da52a3a94aa0b347af6fe90575c1a5192d42d6f41695b3",
    "dream-blender-anime-reference": "758f8b4896c80386c9ebf6598b21a75c24af9688835246582d4cd6631e9ffca9"
}

BEFORE_ORIGIN = {
    "dream-blender-anime-brief": "acfcecf71d4e0811ea8e783be1c44213d1fc210e72f30332e9237811f780bc01",
    "dream-blender-anime-character": "ff41a1e09e3365334c7e05930b6db96b32cbd169bd5894da2281cb3037e54c51",
    "dream-blender-anime-head": "13197c7888287edf9a79c04dbe67ef35819747b3861f00c4403a41a890ebdd76",
    "dream-blender-anime-planning": "28fc3cf89b97d4d9cb384d4681a7a471ed89fab77ebd659fcdada19cf1140782",
    "dream-blender-anime-reference": "eb90697e3cbfc54fde30a1702a7619f774c882a3e8111b871733a08f0a5ae964"
}

BEFORE_FACE_REFINEMENT = {
    "dream-blender-anime-brief": "e4550cdfbd5cbab568bb30e4bf876efa405873efcee89fc1a8675443b708b938",
    "dream-blender-anime-character": "66fef70ac0d87e414111fe71e0e72d2b0e679924c934c8cb9b25ba3a2579616b",
    "dream-blender-anime-hair": "85fca56b32a888a9c223b90da1e2e1cf3665cd84e1bb99685d6e95e6560d02fd",
    "dream-blender-anime-head": "0bd9f2e49c63e0b2819c3f51619976cf7a4ba0df59571556cde3bb89dd0f5a4f"
}

BEFORE_TRIPO_HAIR = {
    "dream-blender-anime-character": "9a4f365b2f4ed16bc9ce25b808a8e5512c41ba185898d09b05cd1e270ed97243",
    "dream-blender-anime-hair": "1b3f69318aece4480952c388e4c22227b50a08d4908364d05ff5ad72d356b8d4"
}

BEFORE_HAIR_PRESERVE = {
    "dream-blender-anime-character": "9f765d5d09239d11606c411419571b601347a9563ee5217fcc0c82903aad9632",
    "dream-blender-anime-hair": "2bb2ff153fce1c3befc0bf2c6482d1e7df9c50f6001e81f469bb82a01163e463"
}

BEFORE_HAIR_FIT = {
    "dream-blender-anime-character": "afc17bb6bb318b6285302e244304c6e8da6a5f53e2f99095f6a816ed2b6a5a7d",
    "dream-blender-anime-hair": "1ba224acec4ddbd6f3dfca8abc4ca2b3f3de2a00ad6a0cbc079d820cf607ab44"
}

BEFORE_CONTINUOUS_RIBBONS = {
    "dream-blender-anime-character": "3c97849a5e7bf21e0c4f99cfd46cf8bff3332afde83c045e5cc4692b022d545b",
    "dream-blender-anime-hair": "3cfce63c733eb31dec9416e180b9942ed0045d672702e5ef46127300be3e196e"
}

BEFORE_GUIDE_CURVES = {
    "dream-blender-anime-character": "89a2460dcaa90b4dbaf34ff1c26db3f18d65dbb2b3c09a1ac9d51dc7e8c5d881",
    "dream-blender-anime-hair": "f6722e8595d88702d4c0eaf1a33060ad8ec5e35a604ae6a137c7f03cf95b7c22"
}

BEFORE_CARDS_FIRST = {
    "dream-blender-anime-character": "a9cc479930e775af90232a0138c321ebc1cf9be94204a94d678f9bd5cbb2d683",
    "dream-blender-anime-hair": "e58b405a033752d5e7bfe51aaa6d52197e80a9a3731bebee466caea094f85422"
}

BEFORE_REFINEMENT = {
    "dream-blender-anime-accessories": "7906ece1ccc2c88ff1bdcd0c190661d79f713b644cda7c49043b527d8a36ee91",
    "dream-blender-anime-character": "fba6c7b67a4058b3fda57c78d61beddf75576fec3d7c884ce26cd33a9d96e3ab",
    "dream-blender-anime-hair": "b24230b9780159110b6ff3ea47315c8a89b8097c04d350cebf6f7df985a88d92",
    "dream-blender-anime-head": "5579dff325397242019a62bbc5494b0bd97c374a06a6d7fd8dc19b00e5b2b405"
}

BEFORE_MOON_TOON = {
    "dream-blender-anime-character": "09dabfe1e22a8eb515466ca5c6fb86917804e9a5629590c01ab41318a0219eee",
    "dream-blender-anime-material": "67fbbe11f51a6f0f2d2abbb14d8341aebec69d8a965f554679ecd2d7e39b296e",
    "dream-blender-anime-ue": "efbbe0073c43d6a98ae13e125ffcde5d7e6eb4cc5d250c20afa425a2b1a450bc",
    "dream-blender-anime-review": "3e6392da3f2439d6a3593e1d2006104a4140234cdc7ee69ff5c84f408d559d8e"
}

def known(folder):
    past = tuple(v.get(folder.name) for v in (V1, PREVIOUS, PREVIOUS_PATCH, V202, FLOW_BASE, POSE_BASE, FLEX_BASE, WARDROBE_BASE, PORTABLE_BASE, BEFORE_RETOPO, PREVIOUS_REFERENCE, BEFORE_BASES, BEFORE_PRODUCTION, BEFORE_COMPARE, BEFORE_ORIGIN, BEFORE_FACE_REFINEMENT, BEFORE_TRIPO_HAIR, BEFORE_HAIR_PRESERVE, BEFORE_HAIR_FIT, BEFORE_CONTINUOUS_RIBBONS, BEFORE_GUIDE_CURVES, BEFORE_CARDS_FIRST, BEFORE_REFINEMENT, BEFORE_MOON_TOON))
    return past + tuple(BUNDLES.get(folder.name, ()))

def fingerprint(p):
    stream = bytearray()
    for f in sorted(p.rglob("*"), key=lambda f:f.as_posix()):
        if f.is_file() and "__pycache__" not in f.parts and f.suffix!=".pyc":
            stream.extend(f.relative_to(p).as_posix().encode()+bytes(1))
            contents = f.read_bytes()
            if f.suffix.lower() != ".blend":
                contents = contents.replace(bytes([13,10]),bytes([10]))
            stream.extend(hashlib.sha256(contents).digest())
    return hashlib.sha256(stream).hexdigest()

def install():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dest',type=Path,default=Path(os.getenv('CODEX_HOME') or Path.home()/'.codex')/'skills')
    parser.add_argument('--check',action='store_true',help='report plan without writing')
    parser.add_argument('--upgrade',action='store_true',help='upgrade only known unmodified releases, preserving the originals')
    a=parser.parse_args()
    dest=a.dest.expanduser().resolve()
    srcs=sorted((ROOT/'skills').glob('dream-blender-anime-*'))
    if len(srcs)!=26 or any(not (p/'SKILL.md').is_file() for p in srcs):
        raise SystemExit('incomplete bundle')
    for name in BASE_ASSETS:
        read_base(name, ROOT)
    for name in ('correctives','expression'):
        if not (ROOT/'skills'/('dream-blender-anime-'+name)/'scripts'/(name+'.py')).is_file():
            raise SystemExit('missing measurement script '+name)
    for path in ('character/tools/wardrobe_check.py', 'character/tools/wardrobe_motion.py', 'clothing/references/refit.md',
                 'clothing/references/motion.md', 'ue/references/wardrobe.md'):
        if not (ROOT/'skills'/('dream-blender-anime-'+path)).is_file():
            raise SystemExit('missing wardrobe resource '+path)
    for path in ('character/tools/hair_guides.py','moon-toon/scripts/check_maps.py',
                 'moon-toon/references/inputs.md', 'moon-toon/references/engine.md',
                 'moon-toon/agents/openai.yaml', 'character/tools/hair_ribbons.py','character/tools/hair_lining.py',
                 'character/tools/hair_fit.py','character/tools/hair_fit_reader.py','character/tools/hair_strips.py',
                 'character/tools/hair_preserve.py', 'character/tools/hair_rays.py', 'character/tools/hair_depth_page.py',
                 'character/tools/hair_pipeline.py', 'character/tools/hair_sections.py', 'character/tools/face_adjust.py', 'character/tools/face_base.py', 'character/tools/compare.py', 'character/tools/stages.py', 'character/tools/prepare.py', 'character/tools/study_bases.py',
                 'lod/scripts/plan_strips.py', 'lod/references/strips.md', 'lod/references/review.md',
                 'character/references/origin.md', 'character/references/production.md', 'character/references/bases.md', 'character/tools/retopo.py', 'character/references/retopo.md',
                 'character/tools/inputs.py', 'character/references/providers.md',
                 'character/references/style.md', 'character/references/replay.md',
                 'hair/references/card-fitting.md', 'hair/references/production.md', 'hair/references/tripo.md', 'hair/references/preserve.md', 'hair/references/fit.md', 'hair/references/guides.md',
                 'character/references/compare.md', 'character/examples/compare-face.json',
                 'character/examples/compare-apose.json'):
        if not (ROOT/'skills'/('dream-blender-anime-'+path)).is_file():
            raise SystemExit('missing portable resource '+path)
    loop = ROOT/'skills'/'dream-blender-anime-review-loop'
    for entry in ('scripts/loop.py', 'scripts/probe_helper.py', 'references/rubric.md', 'references/handoff.md', 'references/landmarks.md'):
        if not (loop/entry).is_file():
            raise SystemExit('missing review-loop resource '+entry)
    todo=[]
    upgrade=set()
    for folder in srcs:
        target=dest/folder.name
        if any(p.is_symlink() for p in folder.rglob('*')) or folder.is_symlink():
            raise SystemExit('unexpected link in source tree')
        if target.is_symlink() or target.resolve()!=target or folder.resolve() in target.parents:
            raise SystemExit('invalid target '+str(target))
        if target.exists():
            if not target.is_dir() or any(p.is_symlink() or p.resolve()!=p for p in target.rglob('*')):
                raise SystemExit('unexpected target structure: '+str(target))
            if files(folder)==files(target) or fingerprint(folder)==fingerprint(target):
                continue
            if a.upgrade and fingerprint(target) in known(folder):
                upgrade.add(folder.name)
                todo.append(folder)
            else:
                raise SystemExit('Existing files differ. Nothing overwritten: '+str(target))
        else:todo.append(folder)
    print('Destination',dest,'new',len(todo)-len(upgrade),'upgrade',len(upgrade),'unchanged',len(srcs)-len(todo))
    if a.check or not todo:return
    dest.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.dream-stage-',dir=dest) as temp:
        for folder in todo:
            stage=Path(temp)/folder.name
            shutil.copytree(folder,stage,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
            if files(stage)!=files(folder):raise RuntimeError('copy verification failed')
        if upgrade:
            backup=Path(tempfile.mkdtemp(prefix='Dream-backup-',dir=dest.parent))
            print('Backup',backup)
        changes=[]
        try:
            for folder in todo:
                target=dest/folder.name
                stage=Path(temp)/folder.name
                saved=None
                if folder.name in upgrade:
                    if fingerprint(target) not in known(folder):raise RuntimeError('target changed')
                    saved=backup/folder.name
                    target.rename(saved)
                elif target.exists():raise FileExistsError(folder.name)
                changes.append((target,stage,saved))
                stage.rename(target)
        except BaseException:
            for target,stage,saved in reversed(changes):
                if not stage.exists():target.rename(stage)
                if saved:saved.rename(target)
            raise
    print('Installed. Start a new session and use $dream-blender-anime-character.')
if __name__=='__main__':install()
