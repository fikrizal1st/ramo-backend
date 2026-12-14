import click
from tiktokcomment import main as comment_main
from tiktokfyp.cli import fyp_cli

@click.group()
def cli():
    """TikTok Scrapper CLI"""
    pass

cli.add_command(comment_main, name="comment")
cli.add_command(fyp_cli, name="fyp")

if __name__ == "__main__":
    cli()
