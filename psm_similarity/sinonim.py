"""Words with the same or related meaning, for the Pensyarah "Cari Tajuk".

Each group is a set of words / phrases that mean the same thing (or belong
together). If the typed title contains ANY word of a group, archive titles
that contain ANOTHER word of the same group are also listed.

Why a list and not Sentence-BERT? The pretrained model is reliable for whole
titles and sentences, but not for single Malay words: it scored
"alam" ~ "penyulitan" at 0.82. A list is exact and easy to explain.

How to add words: write them in lower case, inside one of the { } groups or
in a new group, then restart the web system. Two-word phrases are allowed
("aliran optik"). Do not add very common words such as "sistem".
"""

SINONIM = [
    {"tempahan", "penempahan", "reservasi", "booking", "tempah"},
    {"aliran optik", "optical flow"},
    {"bencana alam", "bencana", "banjir", "tanah runtuh", "gempa bumi", "tsunami", "kemarau", "flood"},
    {"parkir", "parking", "letak kereta"},
    {"kehadiran", "attendance"},
    {"pemantauan", "monitoring", "pantau"},
    {"pintar", "smart"},
    {"permainan", "game", "games"},
    {"kod qr", "qr code", "qr"},
    {"pengecaman muka", "face recognition", "ekspresi muka", "ekpresi muka"},
    {"senjata", "weapon"},
    {"pertanian", "tanaman", "penanaman", "agriculture"},
    {"pemakanan", "makanan", "diet", "nutrition"},
    {"penyiraman", "watering", "siram"},
]
