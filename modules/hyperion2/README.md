# Hyperion2 Parameters

Ниже описаны новые параметры `modules/hyperion2/config.ini`, которые используются в обновленной логике `hyperion2`.

## Новые параметры

`use_getbase`

- Управляет тем, как определяется ключ базы для выбора токена из `LOGIN`.
- `1`: сначала вызывается SQL `getbase(profile_id)`.
- `0`: используется fallback-логика без `getbase`.

`entity`

- Fallback-ключ для `LOGIN`, если `use_getbase=0` или `getbase` не вернул значение.
- Можно указывать одно значение или несколько через запятую.
- Если значений несколько, используется первое непустое значение.
- Кавычки при чтении отбрасываются.

`brands`

- Список брендов через запятую для фильтрации данных по `wares.rep_id`.
- Бренды переводятся в список `rep_id` через SQL `modules/hyperion2/sql/get_repid`.
- Фильтр применяется в `delivery`, `stocks`, `first_stocks`, `decada`, `decadaquant`.
- Если параметр пустой, фильтр по брендам отключен.
- Если по списку брендов не найдено ни одного `rep_id`, выборка принудительно становится пустой.

`decada_batch_size`

- Необязательный числовой параметр.
- Используется для `decada` и `decadaquant`, если в `profile_id` передано несколько профилей.
- Задает размер батча при разбиении списка `profile_id` на несколько SQL-вызовов.
- Если параметр не задан или заполнен некорректно, используется значение `1`.
- Значение должно быть положительным целым числом.

## Порядок выбора LOGIN

1. Если `use_getbase=1`, модуль пытается получить ключ через SQL `getbase(profile_id)`.
2. Если `getbase` не дал результат, используется fallback из `entity`.
3. Если `entity` не задан, модуль пытается использовать `profile_id` как ключ словаря `LOGIN`.
4. Если в `LOGIN` только один ключ, используется он.

## Пример

```ini
[HYPERION2]
use_getbase = 0
entity = 'Алматы'
brands = ФЕРОН, АВЕКСИМА, ФАРМАК
decada_batch_size = 10
```

## Связанные файлы

- `modules/hyperion2/hyperion2.py`
- `modules/hyperion2/sql/get_repid`
- `modules/hyperion2/sql/move`
- `modules/hyperion2/sql/move_alone`
- `modules/hyperion2/sql/stocks`
- `modules/hyperion2/sql/first_stocks`
- `modules/hyperion2/sql/decada`
- `modules/hyperion2/sql/decadaquant`
