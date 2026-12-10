from unittest.mock import patch

import pytest
from agents import GrassPatch, Sheep, Wolf
from model import WolfSheep, WolfSheepScenario
from parameters import ENERGY_COST_PER_STEP


def make_model(**overrides):
    scenario = WolfSheepScenario()
    for name, value in overrides.items():
        setattr(scenario, name, value)
    return WolfSheep(scenario)


def test_speed_is_inherited_by_offspring():
    model = make_model(
        width=3,
        height=3,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
    )
    parent = Sheep(model, energy=240, speed=3, cell=model.grid[(1, 1)])

    parent.spawn_offspring()

    offspring = [
        animal
        for animal in model.agents_by_type[Sheep]
        if animal is not parent
    ][0]
    assert offspring.speed == 3


def test_model_records_actual_birth_and_death_events():
    model = make_model(
        width=4,
        height=4,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
        energy_cost_per_step=2,
        min_energy_to_reproduce=90,
    )
    sheep = Sheep(
        model, energy=1, p_reproduce=0, cell=model.grid[(0, 0)], speed=1
    )
    wolf = Wolf(
        model, energy=200, p_reproduce=1, cell=model.grid[(3, 3)], speed=1
    )

    model._finish_timestep([sheep, wolf])
    model.datacollector.collect(model)
    events = model.datacollector.get_model_vars_dataframe().iloc[-1]

    assert events["Sheep deaths"] == 1
    assert events["Sheep births"] == 0
    assert events["Wolves deaths"] == 0
    assert events["Wolves births"] == 1


def test_sheep_avoids_wolves_before_approaching_grass():
    model = make_model(
        width=7,
        height=7,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
        vision_enabled=True,
        sheep_vision_radius=3,
    )
    sheep = Sheep(model, cell=model.grid[(3, 3)], speed=3)
    wolf = Wolf(model, cell=model.grid[(3, 4)], speed=1)
    GrassPatch(model, 0, cell=model.grid[(3, 2)])

    model._move_round([sheep], 1)

    assert sheep.cell.coordinate in {(2, 2), (4, 2)}
    assert sheep.cell is not wolf.cell


def test_sheep_moves_towards_visible_grass():
    model = make_model(
        width=7,
        height=7,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
        vision_enabled=True,
        sheep_vision_radius=2,
    )
    sheep = Sheep(model, cell=model.grid[(3, 3)], speed=3)
    GrassPatch(model, 0, cell=model.grid[(3, 5)])

    model._move_round([sheep], 1)

    assert sheep.cell.coordinate == (3, 4)


def test_wolf_moves_towards_visible_sheep():
    model = make_model(
        width=7,
        height=7,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
        wolf_vision_radius=2,
    )
    wolf = Wolf(model, cell=model.grid[(3, 3)], speed=3)
    Sheep(model, cell=model.grid[(3, 5)], speed=1)

    model._move_round([wolf], 1)

    assert wolf.cell.coordinate == (3, 4)


def test_animals_choose_the_nearest_visible_target():
    model = make_model(
        width=7,
        height=7,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
        vision_enabled=True,
        sheep_vision_radius=3,
        wolf_vision_radius=3,
    )
    sheep = Sheep(model, cell=model.grid[(3, 3)], speed=3)
    Wolf(model, cell=model.grid[(6, 6)], speed=1)
    GrassPatch(model, 0, cell=model.grid[(3, 5)])
    GrassPatch(model, 0, cell=model.grid[(3, 2)])

    wolf = Wolf(model, cell=model.grid[(0, 0)], speed=3)
    Sheep(model, cell=model.grid[(0, 2)], speed=1)
    Sheep(model, cell=model.grid[(0, 4)], speed=1)

    model._move_round([sheep, wolf], 1)

    assert sheep.cell.coordinate == (3, 2)
    assert wolf.cell.coordinate == (0, 1)


def test_vision_respects_species_radii_and_current_positions():
    model = make_model(
        width=7,
        height=7,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
        vision_enabled=True,
        sheep_vision_radius=1,
        wolf_vision_radius=1,
    )
    sheep = Sheep(model, cell=model.grid[(3, 3)], speed=3)
    wolf = Wolf(model, cell=model.grid[(3, 5)], speed=1)
    prey = Sheep(model, cell=model.grid[(5, 3)], speed=1)
    hunter = Wolf(model, cell=model.grid[(5, 5)], speed=3)

    assert model._vision_destination(sheep) is None
    assert model._vision_destination(hunter) is None

    wolf.cell = model.grid[(3, 4)]
    prey.cell = model.grid[(5, 4)]
    assert model._vision_destination(sheep) is not None
    assert model._vision_destination(hunter) is not None


def test_vision_uses_euclidean_not_square_radius():
    model = make_model(
        width=7,
        height=7,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
        vision_enabled=True,
        sheep_vision_radius=2,
    )
    sheep = Sheep(model, cell=model.grid[(3, 3)], speed=3)
    GrassPatch(model, 0, cell=model.grid[(5, 4)])

    assert model._vision_destination(sheep) is None


def test_vision_uses_toroidal_distance():
    model = make_model(
        width=5,
        height=5,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
        vision_enabled=True,
    )
    sheep = Sheep(model, cell=model.grid[(0, 0)], speed=3)
    GrassPatch(model, 0, cell=model.grid[(0, 4)])

    model._move_round([sheep], 1)

    assert sheep.cell.coordinate == (0, 4)


def test_equally_near_grass_targets_are_random_and_seed_reproducible():
    def selected_targets():
        model = make_model(
            width=7,
            height=7,
            initial_sheep=0,
            initial_wolves=0,
            grass=False,
            vision_enabled=True,
            sheep_vision_radius=2,
        )
        origin = model.grid[(3, 3)]
        sheep = Sheep(model, cell=origin, speed=3)
        GrassPatch(model, 0, cell=model.grid[(3, 2)])
        GrassPatch(model, 0, cell=model.grid[(3, 4)])
        choices = []

        for _ in range(20):
            sheep.cell = origin
            model._move_round([sheep], 1)
            choices.append(sheep.cell.coordinate)

        return choices

    first = selected_targets()
    second = selected_targets()

    assert first == second
    assert set(first) == {(3, 2), (3, 4)}


def test_grass_is_consumed_only_when_sheep_reaches_its_cell():
    model = make_model(
        width=3,
        height=3,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
    )
    grass = GrassPatch(model, 0, cell=model.grid[(1, 2)], food_energy=30)
    sheep = Sheep(model, energy=10, cell=model.grid[(1, 1)], speed=1)

    model._resolve_interactions()

    assert sheep.energy == 10
    assert grass.fully_grown


def test_vision_disabled_keeps_random_neighbor_movement():
    model = make_model(
        width=5,
        height=5,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
        vision_enabled=False,
    )
    sheep = Sheep(model, cell=model.grid[(2, 2)], speed=3)
    Wolf(model, cell=model.grid[(2, 3)], speed=1)
    GrassPatch(model, 0, cell=model.grid[(2, 1)])

    with patch.object(model.random, "choice", return_value=(0, 1)) as choice:
        model._move_round([sheep], 1)

    assert sheep.cell.coordinate == (2, 3)
    choice.assert_called_once()


def test_model_steps_with_vision_enabled_and_disabled():
    for vision_enabled in (True, False):
        model = make_model(
            initial_sheep=3,
            initial_wolves=1,
            vision_enabled=vision_enabled,
            max_steps=0,
        )
        model.step()

        assert model.steps == 1


def test_vision_uses_one_grid_state_per_round_and_recalculates_next_round():
    model = make_model(
        width=7,
        height=7,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
        sheep_vision_radius=5,
        wolf_vision_radius=5,
    )
    animals = [
        Sheep(model, cell=model.grid[(0, 0)], speed=1),
        Sheep(model, cell=model.grid[(0, 3)], speed=2),
        Sheep(model, cell=model.grid[(6, 6)], speed=3),
        Wolf(model, cell=model.grid[(6, 0)], speed=2),
    ]
    grass = GrassPatch(model, 0, cell=model.grid[(3, 3)])
    original_vision_destination = model._vision_destination
    observed_by_round = {1: [], 2: [], 3: []}
    current_round = 1

    def grid_state():
        return tuple(
            (agent.unique_id, agent.cell.coordinate)
            for agent in (*animals, grass)
        )

    def record_vision(animal):
        observed_by_round[current_round].append((animal, grid_state()))
        return original_vision_destination(animal)

    previous_round_state = None
    with patch.object(model, "_vision_destination", side_effect=record_vision):
        for current_round in (1, 2, 3):
            start_state = grid_state()
            if previous_round_state is not None:
                assert start_state == previous_round_state

            model._move_round(animals, current_round)

            observations = observed_by_round[current_round]
            expected_movers = [
                animal
                for animal in animals
                if animal.speed >= 4 - current_round
            ]
            assert [animal for animal, _ in observations] == expected_movers
            assert {state for _, state in observations} == {start_state}

            previous_round_state = grid_state()
            assert previous_round_state != start_state


def test_speed_schedule_and_moore_wrapping():
    model = make_model(
        width=3,
        height=3,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
    )
    animals = [
        Sheep(model, speed=speed, cell=model.grid[(0, 0)])
        for speed in (1, 2, 3)
    ]

    with patch.object(model.random, "choice", return_value=(1, 1)):
        model._move_round(animals, 1)
    assert [animal.cell.coordinate for animal in animals] == [
        (0, 0),
        (0, 0),
        (1, 1),
    ]

    with patch.object(model.random, "choice", return_value=(1, 1)):
        model._move_round(animals, 2)
    assert [animal.cell.coordinate for animal in animals] == [
        (0, 0),
        (1, 1),
        (2, 2),
    ]

    with patch.object(model.random, "choice", return_value=(1, 1)):
        model._move_round(animals, 3)
    assert [animal.cell.coordinate for animal in animals] == [
        (1, 1),
        (2, 2),
        (0, 0),
    ]


def test_shared_grass_is_consumed_once():
    model = make_model(
        width=1,
        height=1,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
    )
    cell = model.grid[(0, 0)]
    grass = GrassPatch(model, 0, cell=cell, food_energy=30)
    sheep = [
        Sheep(model, energy=100, cell=cell, speed=1),
        Sheep(model, energy=100, cell=cell, speed=3),
    ]

    model._resolve_interactions()

    assert [animal.energy for animal in sheep] == [115, 115]
    assert not grass.fully_grown
    assert all(animal.has_eaten for animal in sheep)


def test_initial_grass_patches_use_distinct_random_cells():
    model = make_model(
        width=4,
        height=4,
        initial_sheep=0,
        initial_wolves=0,
        initial_grass_patches=7,
        grass=True,
    )
    grass_cells = [
        patch.cell.coordinate
        for patch in model.agents_by_type[GrassPatch]
    ]

    assert len(grass_cells) == 7
    assert len(set(grass_cells)) == 7


def test_random_seed_is_used_by_default():
    first = make_model(initial_sheep=5, initial_wolves=2, grass=False)
    second = make_model(initial_sheep=5, initial_wolves=2, grass=False)

    assert [
        animal.cell.coordinate
        for animal in first.agents
        if isinstance(animal, (Sheep, Wolf))
    ] == [
        animal.cell.coordinate
        for animal in second.agents
        if isinstance(animal, (Sheep, Wolf))
    ]


def test_invalid_scenario_timing_is_rejected():
    with pytest.raises(ValueError, match="grass_regrowth_time"):
        make_model(grass_regrowth_time=0)
    with pytest.raises(ValueError, match="initial_grass_patches"):
        make_model(grass=False, initial_grass_patches=-1)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("sheep_reproduce", -0.1),
        ("wolf_reproduce", 1.1),
        ("sheep_starting_energy", -1),
        ("energy_from_food_wolf", -1),
        ("energy_cost_per_step", -1),
        ("min_energy_to_reproduce", -1),
    ],
)
def test_invalid_energy_and_reproduction_values_are_rejected(name, value):
    with pytest.raises(ValueError):
        make_model(**{name: value})


def test_grass_reporters_exist_when_grass_is_disabled():
    model = make_model(grass=False)
    data = model.datacollector.get_model_vars_dataframe().iloc[0]

    assert data["Grass"] == 0
    assert data["Grass energy"] == 0


def test_scenario_controls_agent_energy_parameters():
    model = make_model(
        initial_sheep=1,
        initial_wolves=1,
        sheep_starting_energy=12,
        wolf_starting_energy=34,
        energy_from_food_sheep=56,
        energy_from_food_wolf=7,
        energy_cost_per_step=3,
        min_energy_to_reproduce=88,
        grass=False,
    )

    sheep = next(iter(model.agents_by_type[Sheep]))
    wolf = next(iter(model.agents_by_type[Wolf]))
    assert sheep.energy == 12
    assert wolf.energy == 34
    assert sheep.energy_from_food == 56
    assert wolf.energy_from_food == 7
    assert model.energy_cost_per_step == 3
    assert model.min_energy_to_reproduce == 88


def test_shared_predation_consumes_one_sheep_once():
    model = make_model(
        width=1,
        height=1,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
    )
    cell = model.grid[(0, 0)]
    sheep = Sheep(model, energy=60, cell=cell, speed=1)
    wolves = [
        Wolf(model, energy=100, energy_from_food=20, cell=cell, speed=1),
        Wolf(model, energy=100, energy_from_food=20, cell=cell, speed=3),
        Wolf(model, energy=100, energy_from_food=20, cell=cell, speed=2),
    ]

    model._resolve_interactions()

    assert sheep.cell is None
    assert [animal.energy for animal in wolves] == pytest.approx(
        [106.66666666666667] * 3
    )
    assert all(animal.has_eaten for animal in wolves)


def test_predation_assigns_distinct_sheep_to_each_wolf():
    model = make_model(
        width=1,
        height=1,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
    )
    cell = model.grid[(0, 0)]
    sheep = [
        Sheep(model, energy=60, cell=cell, speed=1),
        Sheep(model, energy=80, cell=cell, speed=1),
    ]
    wolves = [
        Wolf(model, energy=100, energy_from_food=20, cell=cell, speed=1),
        Wolf(model, energy=100, energy_from_food=20, cell=cell, speed=1),
    ]

    model._resolve_interactions()

    assert sheep[0].cell is None
    assert sheep[1].cell is None
    assert sorted(animal.energy for animal in wolves) == [120, 120]
    assert all(animal.has_eaten for animal in wolves)


def test_scarce_predation_shares_all_sheep_energy():
    model = make_model(
        width=1,
        height=1,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
    )
    cell = model.grid[(0, 0)]
    sheep = [
        Sheep(model, energy=60, cell=cell, speed=1),
        Sheep(model, energy=80, cell=cell, speed=1),
    ]
    wolves = [
        Wolf(model, energy=100, energy_from_food=20, cell=cell, speed=1)
        for _ in range(3)
    ]

    model._resolve_interactions()

    assert all(animal.cell is None for animal in sheep)
    assert [animal.energy for animal in wolves] == pytest.approx(
        [113.33333333333333] * 3
    )
    assert all(animal.has_eaten for animal in wolves)


def test_scarce_predation_uses_sheep_to_wolf_ratio():
    model = make_model(
        width=1,
        height=1,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
    )
    cell = model.grid[(0, 0)]
    sheep = Sheep(model, energy=60, cell=cell, speed=1)
    wolves = [
        Wolf(model, energy=100, energy_from_food=30, cell=cell, speed=1)
        for _ in range(4)
    ]

    model._resolve_interactions()

    expected_energy = 100 + (1 * 30 / 4)
    assert [animal.energy for animal in wolves] == pytest.approx(
        [expected_energy] * 4
    )
    assert sheep.cell is None


def test_energy_cost_is_paid_once_per_timestep():
    model = make_model(
        width=1,
        height=1,
        initial_sheep=0,
        initial_wolves=0,
        grass=False,
    )
    sheep = Sheep(model, energy=100, cell=model.grid[(0, 0)], speed=3)

    model.step()

    assert sheep.energy == 100 - ENERGY_COST_PER_STEP


def test_speed_distribution_reporters_exist():
    model = make_model(
        width=2,
        height=2,
        initial_sheep=4,
        initial_wolves=4,
        grass=False,
    )
    data = model.datacollector.get_model_vars_dataframe().iloc[0]

    for species in ("Sheep", "Wolves"):
        for speed in (1, 2, 3):
            assert f"{species} speed {speed}" in data


def test_initial_wolves_include_every_speed_group():
    model = make_model(
        initial_sheep=0,
        initial_wolves=3,
        grass=False,
    )

    speeds = {
        wolf.speed
        for wolf in model.agents_by_type[Wolf]
    }

    assert speeds == {1, 2, 3}
