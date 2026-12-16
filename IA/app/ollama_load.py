def model_load_options(num_ctx: int, num_thread: int) -> dict[str, int]:
    """Opciones con las que Ollama carga el modelo. Tienen que ser las mismas en todas las llamadas (precarga,
    retroalimentación, voz y rúbrica): si cambian entre una y otra, Ollama recarga phi4-mini. num_thread 0
    deja que Ollama use todos los núcleos."""
    options = {"num_ctx": num_ctx}
    if num_thread > 0:
        options["num_thread"] = num_thread
    return options
