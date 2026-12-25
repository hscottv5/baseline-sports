"""The words the reports use for each part of the body.

Used by injuries.py, to group rows into injuries, and by classify.py, to tell injury from illness.
"""

import re

# What the reports call each body part, misspellings included. The part named first in the text
# wins. If two match at the same place, the first one here wins.
BODY_PARTS = [(part, re.compile(rf"\b(?:{words})\b", re.IGNORECASE)) for part, words in [
    ("Illness", r"illness|non-? ?covid|covid|virus|viral|flu|influenza|gastro\w*|stomach|migraine|"
                r"headache|infection|sinus\w*|strep|pneumonia|bronchitis|food poisoning|"
                r"dehydration|vertigo|respiratory|tonsil\w*|cold|fever|gi|lung|appendi\w*|dental|"
                r"tooth|oral|wisdom|asthma|congestion|pharyngitis"),
    ("Head", r"concussion|head|forehead|face|facial|nasal|nose|jaw|eye\w*|orbital|oribital|mouth|"
             r"lip|chin|ear|cornea\w*|retina\w*|mandib\w*|maxill\w*|cheek\w*|tmj"),
    ("Neck", r"neck|cervic\w*|trapezius|trap"),
    ("Knee", r"knees?|acl|mcl|lcl|pcl|menisc\w*|patell\w*|tibial plateau|"
             r"(?:medial |lateral )?femoral condyle|it band|poplite\w*"),
    ("Achilles", r"achill\w*"),
    ("Calf", r"calf|calves|soleus|gastrocnemius"),
    ("Ankle", r"ankles?|anke|talus|syndesmosis|peroneal|malleol\w*|"
              r"(?:posterior tibialis|tibialis posterior)"),
    ("Toe", r"toes?|hallux|sesamoid\w*|mtp|1st mp"),
    ("Foot", r"foot|feet|mid-?foot|navicular|metatarsal|plantar\w*|heel|lisfranc|calcaneus|"
             r"retrocalcaneal|cuboid|arch|forefoot"),
    ("Lower Leg", r"lower leg|shins?|tibias?|tibial|tibialis anterior|fibulas?|fibular|"
                  r"(?:superior )?tib/fib|leg"),
    ("Hamstring", r"ham ?strings?"),
    ("Groin", r"groin|adductors?|(?:sports )?hernia|pubic|pubis|pubalgia"),
    ("Hip", r"hips?|iliac|ilium|glut\w*|pelvi\w*|labral|psoas|iliopsoas|flexor"),
    ("Thigh", r"quad\w*|thighs?|femur|femoral|rectus femoris|vastus"),
    ("Back", r"(?:mid)?back|lumbar|disc|sciatic\w*|spine|spinal|thoracic|sacr\w*|si|facet|"
             r"tail ?bone|coccyx"),
    ("Shoulder", r"shoulders?|rotator|clavicle|ac|acromioclavicular|scapula\w*|labrum|"
                 r"collarbone|sternoclavicular"),
    ("Elbow", r"elbows?|ucl|olecranon|triceps?"),
    ("Wrist", r"wrists?|scaphoid|radius|ulna\w*|forearm|tfcc|lunate"),
    ("Hand", r"hands?|fingers?|thumbs?|metacarpal|pinky|pinkie|knuckle|pip|dip|digit"),
    ("Arm", r"arm|biceps?|humerus"),
    ("Torso", r"ribs?|rib ?cage|chest|pec\w*|sternum|sternal|obliques?|abdom\w*|intercostal|"
              r"costal|torso|trunk|flank|kidney|spleen|core"),
]]
