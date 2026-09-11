"""Generate the real-text S-NIAH replacement benchmark.

Why this exists: the synthetic version (niah_generator.py) embeds a fixed
template needle ("...the secret access code for X is N..."). Testing showed
RLM solves that with a single zero-cost `re.findall` inside its own REPL
sandbox, regardless of haystack size or how many hops the needle has --
Python string parsing doesn't care about scale. RULER (Hsieh et al., COLM
2024) hit the same wall and answered it with a "QA" task category: embed
real SQuAD/HotpotQA question-answer pairs in the padded haystack instead of a
synthetic template, since genuine natural-language prose can't be shortcut by
a fixed regex the way a templated needle can. This module does the same
thing at a scale that fits a free-tier budget.

The 11 QA pairs below are real, verbatim examples from the official SQuAD
v1.1 dev set (Rajpurkar et al., 2016; CC BY-SA 4.0, sourced from Wikipedia),
picked for clean short-phrase answers across a range of topics. The
surrounding haystack padding is still the same procedurally generated,
non-copyrighted filler text used by niah_generator.py.

Run once to (re)generate data/s_niah_real_subset.json:
    python -m src.real_niah_generator
"""

import json
import random
from pathlib import Path

from src import config
from src.filler_text import (
    DEPTHS,
    EXTRA_LONG_DEPTHS,
    GENERATION_SEED,
    TIERS,
    insert_needle,
    make_haystack,
)

REAL_QA_PAIRS = [
    {
        "title": "Warsaw",
        "context": "Warsaw's population is estimated at 1.740 million residents within a greater metropolitan area of 2.666 million residents, which makes Warsaw the 9th most-populous capital city in the European Union. The city limits cover 516.9 square kilometres (199.6 sq mi), while the metropolitan area covers 6,100.43 square kilometres (2,355.39 sq mi). Warsaw is an alpha global city, a major cultural, political and economic hub, and the country's seat of government. Its historical Old Town was designated a UNESCO World Heritage Site. The Warsaw Uprising, which began in August 1944 as part of a nationwide rebellion, Operation Tempest, was the single largest military effort taken by any European resistance movement during World War II.",
        "question": "When did the Warsaw Uprising begin?",
        "answer": "August 1944",
    },
    {
        "title": "Super_Bowl_50",
        "context": "The Broncos took an early lead in Super Bowl 50 and never trailed. Newton was limited by Denver's defense, which sacked him seven times and forced him into three turnovers, including a fumble which they recovered for a touchdown. Denver linebacker Von Miller was named Super Bowl MVP, recording five solo tackles, 2\u00bd sacks, and two forced fumbles.",
        "question": "What position does Von Miller play?",
        "answer": "linebacker",
    },
    {
        "title": "Genghis_Khan",
        "context": "Today, statues of Genghis Khan hold a place of prominence in Mongolia, as well as regions of China and other areas of Asia that were once part of the Mongol Empire. A monumental, 40-meter tall, stainless steel statue of Genghis Khan on horseback marks the location where legend says he found a golden whip, in Tsonjin Boldog, near Ulaanbaatar, the capital of Mongolia. Genghis Khan and his empire have also been described as bringing about unprecedented cultural exchange across Eurasia.",
        "question": "What city is near a major statue of Genghis Khan?",
        "answer": "Ulaanbaatar",
    },
    {
        "title": "Chloroplast",
        "context": "Chloroplasts use energy from sunlight to convert water, and carbon dioxide into oxygen and simple sugars, which the plant then uses to fuel its growth, in a process known as photosynthesis. Chloroplasts capture light energy to conserve free energy in the form of ATP and reduce NADP to NADPH through a complex set of processes called the light reactions. Chloroplasts then use ATP and NADPH to convert CO2 into organic molecules, such as glucose, in a process known as the Calvin cycle, which is independent of light, hence being called a dark reaction.",
        "question": "What is the process of turning CO2 into organic molecules called?",
        "answer": "the Calvin cycle",
    },
    {
        "title": "Rhine",
        "context": "The most scenic parts of the river are classified as UNESCO world heritage sites, the Upper Middle Rhine Valley, stretching 65 kilometres (40 mi) between Koblenz and Rudesheim/Bingen, and the Grand Bruch canal. The Middle Rhine Valley is considered the epitome of the Rhine romanticism, with its many castles perched on hills and cliffs overlooking the river, and its many vineyards clinging to steep slopes.",
        "question": "What is considered the epitome of the Rhine romanticism? ",
        "answer": "Middle Rhine Valley",
    },
    {
        "title": "Sky_(United_Kingdom)",
        "context": "Sky's satellite-delivered digital television service was launched on 1 October 1998, using the Astra 2A satellite. Uptake was rapid: within 30 days, 100,000 digiboxes had been sold, and by March 1999 over 1 million households had made the switch from analogue to digital. Sky offered free digiboxes and installation to encourage viewers to move to digital, a move that its terrestrial rival ONdigital struggled to compete with.",
        "question": "Within the 30 days how many digiboxes had been sold?",
        "answer": "100,000",
    },
    {
        "title": "European_Union_law",
        "context": "The European Union has also legislated in a range of other social fields. The Working Time Directive gives every worker the right to at least four weeks paid holiday a year. The Parental Leave directive, created in 1996, gives parents the right to take unpaid leave for the care of a child, up to an agreed age, and the Equal Treatment Directive 2006 codified past case law on sex discrimination in employment.",
        "question": "When was the Parental Leave directive created?",
        "answer": "1996",
    },
    {
        "title": "Oxygen",
        "context": "Elevated O2 concentrations lead to increased flame and explosion risk. The 1967 Apollo 1 fire that killed three astronauts is thought to have spread so rapidly because the capsule was pressurized with pure oxygen but at a slightly higher pressure than atmospheric, instead of the 1/3 normal pressure that would be used in a mission. Fire and explosion hazards also exist when concentrated oxidants and fuels are brought into close proximity; an event known as an oxidizer leak. Other sources of high oxidative potential that can add to a fire include compounds of oxygen with a high oxidative potential, such as peroxides, chlorates, nitrates, perchlorates, and dichromates.",
        "question": "What other sources of high oxidative potential can add to a fire?",
        "answer": "compounds of oxygen",
    },
    {
        "title": "Fresno,_California",
        "context": "Downtown Fresno is undergoing a citywide revitalization plan since the early 2000s, and features many nightlife establishments and restaurants along the Fulton Mall and Tower District areas. The Tower District, north of Downtown, is known as the center for the heavy metal and alternative rock community, and is home to many bars, coffee shops, and the historic Tower Theatre. It is also considered the center of the LGBT community in Fresno.",
        "question": "Which district in Fresno is known as the center for the heavy metal community?",
        "answer": "Tower District",
    },
    {
        "title": "Victoria_(Australia)",
        "context": "Agriculture and associated land use is the state's next most significant land use, with broadacre cropping and livestock grazing the dominant land uses, and irrigated cropping and horticulture occurring on a smaller scale, but with a proportionally higher economic input. Approximately 136,000 people are employed in agriculture, forestry and fishing in Victoria, generating $11.3 billion (2003-04) in gross value of production, of which $6.2 billion is exported overseas, an increase of 17% from the previous year.",
        "question": "What percentage was the increase of agricultural products in 2003-04?",
        "answer": "17%",
    },
    {
        "title": "Private_school",
        "context": "In 1972, the Supreme Court of the United States, in Wisconsin v. Yoder, exempted Amish children from public school attendance beyond eighth grade, as compulsory high school attendance was seen to interfere with the free exercise of religious beliefs. Private schools have generally been favorably viewed by American courts, since compulsory public education was itself once seen as a violation of parental and religious liberty.",
        "question": "In what year was Wisconsin v. Yoder decided at the Supreme Court?",
        "answer": "1972",
    },
]


def build_example(
    rng: random.Random,
    example_id: str,
    target_words: int,
    depth_fraction: float,
    qa: dict,
) -> dict:
    sentences = make_haystack(rng, target_words)
    # The needle is the real SQuAD paragraph itself -- genuine prose, not a
    # regex-matchable template.
    context = insert_needle(sentences, qa["context"], depth_fraction)
    return {
        "id": example_id,
        "task_type": "long_context",
        "context": context,
        "question": qa["question"],
        "answer": qa["answer"],
        "source_title": qa["title"],
        "context_words": len(context.split()),
        "needle_depth_fraction": depth_fraction,
    }


def generate_examples() -> list[dict]:
    rng = random.Random(GENERATION_SEED)
    examples = []
    qa_index = 0

    for tier_name, target_words in TIERS:
        for depth in DEPTHS:
            qa = REAL_QA_PAIRS[qa_index % len(REAL_QA_PAIRS)]
            example_id = f"s_niah_real_{tier_name}_{int(depth * 100)}pct"
            examples.append(build_example(rng, example_id, target_words, depth, qa))
            qa_index += 1

    for depth in EXTRA_LONG_DEPTHS:
        qa = REAL_QA_PAIRS[qa_index % len(REAL_QA_PAIRS)]
        example_id = f"s_niah_real_long_{int(depth * 100)}pct"
        examples.append(build_example(rng, example_id, 8000, depth, qa))
        qa_index += 1

    return examples


def main() -> None:
    examples = generate_examples()
    output_path = Path(config.SNIAH_BENCHMARK_PATH)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(examples, file, indent=2)

    print(f"Wrote {len(examples)} real-text S-NIAH examples to {output_path}")
    for example in examples:
        print(
            f"  {example['id']}: [{example['source_title']}] "
            f"{example['context_words']} words, answer={example['answer']!r}"
        )


if __name__ == "__main__":
    main()
