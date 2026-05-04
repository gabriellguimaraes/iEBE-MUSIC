#!/usr/bin/env python3
"""This script generates the job submission script on OSG"""


import argparse
import sys
from os import path, makedirs
import random
import tarfile

FILENAME = "singularity.submit"
OVERLAY_FILENAME = "iebe_music_workflow_overlay.tar.gz"

def print_usage():
    """This function prints out help messages"""
    print("Usage: {} ".format(sys.argv[0].split("/")[-1])
          + "Njobs Nevents_per_job N_threads SingularityImage ParameterFile "
          + "jobId [bayesFile] [--seed BASE_SEED] [--workflow-overlay]")


def create_workflow_overlay():
    """Package patched workflow files to run with the stock OSG image."""
    repo_root = path.abspath(path.join(path.dirname(__file__), "..", ".."))
    files_to_package = [
        ("generate_jobs.py", path.join(repo_root, "generate_jobs.py")),
        ("config/parameters_dict_master.py",
         path.join(repo_root, "config", "parameters_dict_master.py")),
    ]
    with tarfile.open(OVERLAY_FILENAME, "w:gz") as tar:
        for archive_name, file_path in files_to_package:
            tar.add(file_path, arcname=archive_name)


def transfer_input_files(para_dict_):
    """Return the comma-separated HTCondor input transfer list."""
    input_files = [para_dict_['paraFile']]
    if para_dict_['bayesFlag']:
        input_files.append(para_dict_['bayesFile'])
    if para_dict_['workflowOverlay']:
        input_files.append(OVERLAY_FILENAME)
    return ", ".join(input_files)


def write_submission_script(para_dict_):
    jobName = "iEBEMUSIC_{}".format(para_dict_["job_id"])
    if para_dict_["random_seed"] is None:
        random_seed = random.SystemRandom().randint(0, 10000000)
    else:
        random_seed = para_dict_["random_seed"]
    imagePathHeader = "osdf://"
    script = open(FILENAME, "w")
    if para_dict_["bayesFlag"]:
        script.write("""universe = vanilla
executable = run_singularity.sh
arguments = {0} $(Process) {1} {2} {3} {4}
""".format(para_dict_["paraFile"], para_dict_["n_events_per_job"],
           para_dict_["n_threads"], random_seed, para_dict_["bayesFile"]))
    else:
        script.write("""universe = vanilla
executable = run_singularity.sh
arguments = {0} $(Process) {1} {2} {3}
""".format(para_dict_["paraFile"], para_dict_["n_events_per_job"],
           para_dict_["n_threads"], random_seed))
    script.write("""
JobBatchName = {0}

should_transfer_files = YES
WhenToTransferOutput = ON_EXIT

+SingularityImage = "{1}"
Requirements = SINGULARITY_CAN_USE_SIF && StringListIMember("stash", HasFileTransferPluginMethods)
""".format(jobName, imagePathHeader + para_dict_["image_with_path"]))

    script.write("""
transfer_input_files = {0}
""".format(transfer_input_files(para_dict_)))

    script.write(
            "transfer_checkpoint_files = playground/event_0/EVENT_RESULTS_$(Process).tar.gz\n")

    script.write("""
transfer_output_files = playground/event_0/EVENT_RESULTS_$(Process)/spvn_results_$(Process).h5

error = log/job.$(Cluster).$(Process).error
output = log/job.$(Cluster).$(Process).output
log = log/job.$(Cluster).$(Process).log

#+JobDurationCategory = "Long"
max_idle = 1000

# remove the failed jobs
periodic_remove = (ExitCode == 73)

# auto release hold jobs if they are caused by data transfer issues on OSG
periodic_release = ((HoldReasonCode == 13 || HoldReasonCode == 26) && (time() - EnteredCurrentStatus) > 1200 )

checkpoint_exit_code = 85

# Send the job to Held state on failure.
on_exit_hold = (ExitBySignal == True) || (ExitCode != 0 && ExitCode != 73)

# The below are good base requirements for first testing jobs on OSG,
# if you don't have a good idea of memory and disk usage.
request_cpus = {0:d}
request_memory = 2 GB
request_disk = 2 GB

# Queue one job with the above specifications.
queue {1:d}""".format(para_dict_["n_threads"], para_dict_["n_jobs"]))
    script.close()


def write_job_running_script(para_dict_):
    script = open("run_singularity.sh", "w")
    script.write("""#!/usr/bin/env bash

parafile=$1
processId=$2
nHydroEvents=$3
nthreads=$4
seed=$5

# Run the singularity container
export PYTHONIOENCODING=utf-8
export PATH="${PATH}:/usr/lib64/openmpi/bin:/usr/local/gsl/2.5/x86_64/bin"
export LD_LIBRARY_PATH="${LD_LIBRARY_PATH}:/usr/local/lib:/usr/local/gsl/2.5/x86_64/lib64"

printf "Start time: `/bin/date`\\n"
printf "Job is running on node: `/bin/hostname`\\n"
printf "system kernel: `uname -r`\\n"
printf "Job running as user: `/usr/bin/id`\\n"

generateJobs="python3 /opt/iEBE-MUSIC/generate_jobs.py"
if [ -f __OVERLAY_FILENAME__ ]; then
    rm -fr iebe_runtime
    mkdir -p iebe_runtime
    tar -xzf __OVERLAY_FILENAME__ -C iebe_runtime
    ln -s /opt/iEBE-MUSIC/codes iebe_runtime/codes
    ln -s /opt/iEBE-MUSIC/utilities iebe_runtime/utilities
    ln -s /opt/iEBE-MUSIC/EOS_database iebe_runtime/EOS_database
    mkdir -p iebe_runtime/config
    for configItem in /opt/iEBE-MUSIC/config/*; do
        configBase=`basename "$configItem"`
        if [ "$configBase" != "parameters_dict_master.py" ] && [ ! -e "iebe_runtime/config/$configBase" ]; then
            ln -s "$configItem" "iebe_runtime/config/$configBase"
        fi
    done
    generateJobs="python3 iebe_runtime/generate_jobs.py"
fi

""".replace("__OVERLAY_FILENAME__", OVERLAY_FILENAME))
    if para_dict_["bayesFlag"]:
        script.write("""bayesFile=$6

${generateJobs} -w playground -c OSG -par ${parafile} -id ${processId} -n_th ${nthreads} -n_urqmd ${nthreads} -n_hydro ${nHydroEvents} -seed ${seed} -b ${bayesFile} --nocopy --continueFlag
""")
    else:
        script.write("""
${generateJobs} -w playground -c OSG -par ${parafile} -id ${processId} -n_th ${nthreads} -n_urqmd ${nthreads} -n_hydro ${nHydroEvents} -seed ${seed} --nocopy --continueFlag
""")

    script.write("""
if [ -f EVENT_RESULTS_${processId}.tar.gz ]; then
    mv EVENT_RESULTS_${processId}.tar.gz playground/event_0/
fi
cd playground/event_0
bash submit_job.script
status=$?
if [ $status -ne 0 ]; then
    exit $status
fi
""")
    script.close()


def main(para_dict_):
    if para_dict_['workflowOverlay']:
        create_workflow_overlay()
    write_submission_script(para_dict_)
    write_job_running_script(para_dict_)
    logFolderName = "log"
    if not path.exists(logFolderName):
        makedirs(logFolderName)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        print_usage()
        exit(0)
    parser = argparse.ArgumentParser(
        description="Generate iEBE-MUSIC OSG submission files",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("Njobs", type=int)
    parser.add_argument("Nevents_per_job", type=int)
    parser.add_argument("N_threads", type=int)
    parser.add_argument("SingularityImage")
    parser.add_argument("ParameterFile")
    parser.add_argument("jobId")
    parser.add_argument("bayesFile", nargs="?", default="")
    parser.add_argument("--seed",
                        type=int,
                        default=None,
                        help=("fixed base seed embedded in the submit file; "
                              + "default chooses a fresh random seed"))
    parser.add_argument("--workflow-overlay",
                        action="store_true",
                        help=("transfer patched workflow Python files and run "
                              + "them with the existing Singularity image"))
    args = parser.parse_args()

    bayesFlag = (args.bayesFile != "")
    SINGULARITY_IMAGE_PATH = args.SingularityImage
    SINGULARITY_IMAGE = SINGULARITY_IMAGE_PATH.split("/")[-1]

    para_dict = {
        'n_jobs': args.Njobs,
        'n_events_per_job': args.Nevents_per_job,
        'n_threads': args.N_threads,
        'image_name': SINGULARITY_IMAGE,
        'image_with_path': SINGULARITY_IMAGE_PATH,
        'paraFile': args.ParameterFile,
        'job_id': args.jobId,
        'bayesFlag': bayesFlag,
        'bayesFile': args.bayesFile,
        'random_seed': args.seed,
        'workflowOverlay': args.workflow_overlay,
    }

    main(para_dict)

