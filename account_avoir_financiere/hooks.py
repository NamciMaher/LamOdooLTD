def post_init_hook(env):
    """Create the AVF sales journal for every company already on the database."""
    env['account.journal']._ensure_avoir_financiere_journals()
