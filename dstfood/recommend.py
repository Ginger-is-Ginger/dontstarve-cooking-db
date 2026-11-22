# -*- coding: utf-8 -*-
"""组合推荐引擎。

设计要点
--------
* **一种需求可能对应多种食物特点**：需求（need）不直接对应某个字段，而是映射到
  一组「效果（effect）」，每个效果有自己的强度函数。比如「回复生命」既可以由
  直接的生命值回复满足，也可以由彩虹糖豆那样的**持续回复**满足——这正是需求
  描述里明确要求的行为。
* **已有食材与角色只作排序参考**：不把它们当硬性过滤条件，而是折算成加分项；
  只有在角色存在明确的饮食禁忌（薇格弗德/沃特）时才做硬性剔除。
* 推荐结果同时给出「为什么推荐你」的理由分解，便于玩家理解排序依据。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

from .cooking import CrockPot, reachable_with
from .registry import Character, Entity, Need, Registry

__all__ = [
    "Suggestion",
    "ComboSuggestion",
    "effect_strength",
    "score_entity",
    "recommend",
    "recommend_combinations",
]


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


# ---------------------------------------------------------------------------
# 效果强度：把「数值」折算到 0~1，便于不同效果放在同一尺度上比较
# ---------------------------------------------------------------------------

def _st_health(e: Entity) -> float:
    # 单件食物最高生命回复为 100（曼德拉草汤/烤曼德拉草）
    return _clamp(e.health / 100.0) if e.health > 0 else 0.0


def _st_hunger(e: Entity) -> float:
    return _clamp(e.hunger / 150.0)


def _st_sanity(e: Entity) -> float:
    return _clamp(e.sanity / 50.0) if e.sanity > 0 else 0.0


def _has(e: Entity, tag: str) -> bool:
    return tag in e.effect_tags


def _st_health_regen(e: Entity) -> float:
    # 彩虹糖豆在 2 分钟内共回复约 120 点生命，强度不低于一次性大回复
    return 1.0 if _has(e, "health_regen") else 0.0


def _st_sanity_regen(e: Entity) -> float:
    return 0.75 if _has(e, "sanity_regen") else 0.0


def _st_hunger_regen(e: Entity) -> float:
    return 0.80 if _has(e, "hunger_regen") else 0.0


def _temp_strength(e: Entity) -> float:
    dur = float(e.get("temperature_duration") or 0)
    if not e.get("temperature"):
        return 0.0
    return _clamp(0.55 + 0.45 * _clamp(dur / 15.0))


def _st_warm(e: Entity) -> float:
    return _temp_strength(e) if e.get("temperature") == "hot" else 0.0


def _st_cold(e: Entity) -> float:
    return _temp_strength(e) if e.get("temperature") == "cold" else 0.0


def _st_light(e: Entity) -> float:
    return 0.90 if _has(e, "light") else 0.0


def _st_sleep_resist(e: Entity) -> float:
    return 1.0 if _has(e, "sleep_resist") else 0.0


def _st_electric(e: Entity) -> float:
    return 1.0 if _has(e, "electric_attack") else 0.0


def _st_dry(e: Entity) -> float:
    return 1.0 if _has(e, "dry") else 0.0


def _st_nochill(e: Entity) -> float:
    return 0.90 if _has(e, "nochill") else 0.0


def _st_sleep(e: Entity) -> float:
    return 0.70 if _has(e, "sleep") else 0.0


def _st_long_shelf(e: Entity) -> float:
    perish = e.perish
    if perish is None:
        return 1.0
    return _clamp(perish / 40.0)


def _st_no_monster(e: Entity) -> float:
    return 0.0 if _has(e, "monster") else 1.0


def _st_monster_risk(e: Entity) -> float:
    return 0.0 if _has(e, "monster_risk") else 1.0


EFFECT_FUNCS = {
    "health_value": _st_health,
    "hunger_value": _st_hunger,
    "sanity_value": _st_sanity,
    "health_regen": _st_health_regen,
    "sanity_regen": _st_sanity_regen,
    "hunger_regen": _st_hunger_regen,
    "warm": _st_warm,
    "cold": _st_cold,
    "light": _st_light,
    "sleep_resist": _st_sleep_resist,
    "electric_attack": _st_electric,
    "dry": _st_dry,
    "nochill": _st_nochill,
    "sleep": _st_sleep,
    "long_shelf": _st_long_shelf,
    "no_monster": _st_no_monster,
}


def effect_strength(entity: Entity, effect: str) -> float:
    """某个实体在某项效果上的强度（0~1）。"""
    fn = EFFECT_FUNCS.get(effect)
    return fn(entity) if fn else 0.0


def _utility(e: Entity) -> float:
    """没有任何需求时的通用「好吃程度」。"""
    base = 0.45 * _st_hunger(e) + 0.32 * _st_health(e) + 0.23 * _st_sanity(e)
    special = len(e.effect_tags & {
        "health_regen", "sanity_regen", "light", "warm", "cold",
        "sleep_resist", "electric_attack", "dry",
    })
    return base + 0.06 * special


def _cheapness(e: Entity, pot: CrockPot | None) -> float:
    """0~1，越大越「省食材」。稀有度 1 最便宜、5 最贵。"""
    rarity = float(e.get("rarity") or 3)
    if e.is_dish and pot is not None:
        cost = pot.recipe_cost(e.id)
        if cost:
            rarity = cost / 4.0
    return _clamp(1.0 - (rarity - 1.0) / 4.0)


def _safety(e: Entity) -> float:
    """0~1，越大越「无副作用」。"""
    penalty = 0.0
    if e.health < 0:
        penalty += min(0.5, abs(e.health) / 40.0)
    if e.sanity < 0:
        penalty += min(0.5, abs(e.sanity) / 40.0)
    if _has(e, "monster"):
        penalty += 0.25
    return _clamp(1.0 - penalty)


# ---------------------------------------------------------------------------
# 打分
# ---------------------------------------------------------------------------

@dataclass
class Suggestion:
    entity: Entity
    score: float
    reasons: list[str] = field(default_factory=list)
    breakdown: dict[str, float] = field(default_factory=dict)
    recipe: list[str] | None = None
    achievable: bool | None = None
    missing: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return self.entity.label()


def need_score(entity: Entity, need: Need, pot: CrockPot | None = None) -> float:
    """某个实体满足某项需求的强度（0~1）。"""
    if need.id == "efficiency":
        return 0.55 * _utility(entity) + 0.45 * _cheapness(entity, pot)
    if need.id == "safe":
        return _safety(entity)

    best = 0.0
    for spec in need.effects:
        eff = spec.get("effect")
        weight = float(spec.get("weight") or 1.0)
        best = max(best, effect_strength(entity, eff) * weight)
    return best


def score_entity(
    entity: Entity,
    *,
    registry: Registry,
    pot: CrockPot | None = None,
    needs: Sequence[Need] = (),
    character: Character | None = None,
    have: Sequence[str] = (),
) -> Suggestion:
    """给单个实体打分，并生成人话理由。"""
    reasons: list[str] = []
    breakdown: dict[str, float] = {}

    if needs:
        per_need = {nd.id: need_score(entity, nd, pot) for nd in needs}
        covered = [k for k, v in per_need.items() if v > 0.05]
        base = sum(per_need.values()) / len(needs)
        coverage = len(covered) / len(needs)
        # 需求命中为主；综合收益与「省食材」作为并列时的次级排序依据
        utility = _utility(entity)
        cheap = _cheapness(entity, pot)
        score = 0.80 * base + 0.30 * coverage + 0.18 * utility + 0.10 * cheap
        breakdown["base"] = base
        breakdown["coverage"] = coverage
        breakdown["utility"] = utility
        breakdown["cheapness"] = cheap
        for nd in needs:
            v = per_need[nd.id]
            if v > 0.05:
                reasons.append(f"满足「{nd.name_zh}」({v:.2f})")
        if not covered:
            reasons.append("未能满足所列需求，仅作备选")
    else:
        score = _utility(entity) + 0.10 * _cheapness(entity, pot)
        breakdown["utility"] = score
        reasons.append(
            f"综合收益：饱食 {entity.hunger:g} / 生命 {entity.health:+g} / "
            f"理智 {entity.sanity:+g}"
        )

    # 角色亲密度
    if character is not None:
        fav = character.raw.get("favorite_food")
        if fav and entity.id == fav:
            mult = float(character.raw.get("affinity_multiplier") or 1.0)
            bonus = 0.20 + 0.10 * _clamp((mult - 1.0) / 1.6)
            score += bonus
            breakdown["favorite"] = bonus
            reasons.append(
                f"{character.name_zh}最喜欢的食物（饱食 ×{mult:g}，额外 +15 饱食）"
            )

    # 现有食材（只加分，不过滤）
    achievable: bool | None = None
    missing: list[str] = []
    recipe: list[str] | None = None
    if have:
        if entity.is_dish and pot is not None:
            ok, _ = reachable_with(pot, entity.id, have)
            achievable = ok
            if ok:
                score += 0.55
                breakdown["have_bonus"] = 0.55
                reasons.append("用现有食材就能做出来")
            else:
                # 用「需求」而不是「具体几根胡萝卜」来表达缺口
                from .cooking import missing_requirements

                reqs = missing_requirements(pot, entity.id, have)
                missing = reqs
                if reqs:
                    if len(reqs) == 1:
                        score += 0.30
                        breakdown["have_bonus"] = 0.30
                    elif len(reqs) <= 3:
                        score += 0.15
                        breakdown["have_bonus"] = 0.15
                    else:
                        score += 0.05
                        breakdown["have_bonus"] = 0.05
                    reasons.append("还差：" + "、".join(reqs[:4]))
                else:
                    reasons.append("配方需求都满足，但现有食材凑出的组合会被更高优先级的料理截胡")
        else:
            if entity.id in set(have):
                score += 0.30
                breakdown["have_bonus"] = 0.30
                achievable = True
                reasons.append("就在你现有的食材里")
            else:
                achievable = False

    # 轻微惩罚负面效果
    penalty = 0.0
    if entity.health < 0:
        penalty += 0.06
    if entity.sanity < 0:
        penalty += 0.05
    if _has(entity, "monster"):
        penalty += 0.06
    if penalty:
        score -= penalty
        breakdown["penalty"] = -penalty
        reasons.append("含有负面效果，注意食用时机")

    if recipe is None and entity.is_dish and pot is not None:
        sets = pot.find_ingredient_sets(entity.id, limit=1)
        recipe = sets[0] if sets else None

    return Suggestion(
        entity=entity,
        score=score,
        reasons=reasons,
        breakdown=breakdown,
        recipe=recipe,
        achievable=achievable,
        missing=missing,
    )


def _diet_allows(registry: Registry, character: Character | None, entity: Entity) -> bool:
    if character is None:
        return True
    for rule_id in character.raw.get("diet_rules") or ():
        rule = registry.diet_rules.get(rule_id) or {}
        ftype = (entity.get("food_type") or "").upper()
        allowed = {t.upper() for t in rule.get("allowed_food_types") or ()}
        forbidden = {t.upper() for t in rule.get("forbidden_food_types") or ()}
        if allowed and ftype not in allowed:
            return False
        if forbidden and ftype in forbidden:
            return False
    return True


def recommend(
    registry: Registry,
    *,
    character: Character | None = None,
    needs: Sequence[Need] = (),
    have: Sequence[str] = (),
    exclude: Sequence[str] = (),
    kinds: Sequence[str] = ("dish", "ingredient"),
    pot: CrockPot | None = None,
    top: int = 10,
) -> list[Suggestion]:
    """按需求/角色/现有食材给所有候选实体排序。"""
    exclude_ids = set(exclude)
    suggestions: list[Suggestion] = []
    for ent in registry.entities.values():
        if ent.id in exclude_ids:
            continue
        if kinds and ent.kind not in kinds:
            continue
        if not _diet_allows(registry, character, ent):
            continue
        sug = score_entity(
            ent,
            registry=registry,
            pot=pot,
            needs=needs,
            character=character,
            have=have,
        )
        if needs and sug.breakdown.get("coverage", 0) == 0 and not sug.breakdown.get("favorite"):
            # 完全没命中需求的，除非是角色最爱，否则不进榜
            continue
        suggestions.append(sug)

    suggestions.sort(key=lambda s: (-s.score, s.entity.name_zh))
    return suggestions[:top]


# ---------------------------------------------------------------------------
# 「我这堆食材该怎么配」——直接枚举 4 格组合
# ---------------------------------------------------------------------------

@dataclass
class ComboSuggestion:
    dish: Entity
    combo: list[str]
    score: float
    prob: float
    reasons: list[str] = field(default_factory=list)

    def combo_label(self, registry: Registry) -> str:
        return " + ".join(
            registry.entities[i].name_zh if i in registry.entities else i
            for i in self.combo
        )


def recommend_combinations(
    registry: Registry,
    pot: CrockPot,
    have: Mapping[str, int] | Sequence[str],
    *,
    character: Character | None = None,
    needs: Sequence[Need] = (),
    top: int = 8,
) -> list[ComboSuggestion]:
    """把玩家现有食材按 4 个一组枚举，挑出最值得做的组合。"""
    if not have:
        return []
    possible = pot.possible_results(have)
    if not possible:
        return []

    out: list[ComboSuggestion] = []
    for dish_id, info in possible.items():
        dish: Entity = info["dish"]
        if not _diet_allows(registry, character, dish):
            continue
        sug = score_entity(
            dish,
            registry=registry,
            pot=pot,
            needs=needs,
            character=character,
            have=(),
        )
        reasons = list(sug.reasons)
        reasons.append(f"用这批食材能做出（约占 {info['prob']*100:.0f}% 的组合）")
        out.append(
            ComboSuggestion(
                dish=dish,
                combo=list(info["combos"][0]),
                score=sug.score,
                prob=info["prob"],
                reasons=reasons,
            )
        )
    out.sort(key=lambda c: (-c.score, -c.prob))
    return out[:top]
